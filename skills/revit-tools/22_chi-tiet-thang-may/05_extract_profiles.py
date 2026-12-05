# -*- coding: utf-8 -*-
"""Offline (Python 3.12, no Revit): DWG line work (01_dwg-read/geom.txt) -> family coordinates -> 06_profiles.json.

Family coordinates (mm), the same for every lift type:
  X = along the wall, + to the right when you stand in the lobby facing the lift door, 0 = opening centre
  Y = up, 0 = SFL (structural floor); the builder shifts Y so the family origin sits on the top line (solid wall)
  Z = out of the wall into the lobby, 0 = lobby face of the shaft wall
Three drawings per lift type: 'elev' (XY, shown in elevations), 'plan' (XZ, shown in plans),
'side' (YZ, shown in sections along the door = section 2-2).

Reference points were read from the DWG dimensions (02_sizes-from-dwg.md, dims_model.py):
  typical: VP11 elev opening x 6085.3..7285.3, SFL y 4309; VP12 plan opening y 5985.3..7189.3, lobby face x 14762.9;
           VP10 side lobby face x 16915.2, SFL y 5281
  garbage: VP5 elev opening x 5757.1..6957.1, SFL y -1414.6; VP1 plan opening y -806.9..393.1, lobby face x 23947.7;
           VP4 side lobby face x 16955.2 (A-Column outline; the drawn wall is 340 there: Cần xác nhận lại), SFL y -1414.6
Usage: python 05_extract_profiles.py <geom.txt> <out.json> [<plot.png>]
"""
import sys, json, math

REFS = {
    "TM": {  # thang máy điển hình / PCCC
        "elev": {"vp": 11, "map": lambda x, y: (x - 6685.3, y - 4309.0)},
        "plan": {"vp": 12, "map": lambda x, y: (y - 6587.3, x - 14762.9)},
        "side": {"vp": 10, "map": lambda x, y: (x - 16915.2, y - 5281.0)},   # -> (Z, Y)
        "sizes": {"opening_w": 1200, "door_w": 1000, "frame_strip": 50, "ffl": 50, "door_h": 2100,
                  "top": 2650, "panel_h": 500, "wall_t": 300, "shaft_w": 2300},
    },
    "TMR": {  # thang máy rác
        "elev": {"vp": 5, "map": lambda x, y: (x - 6357.1, y + 1414.6)},
        "plan": {"vp": 1, "map": lambda x, y: (y + 206.9, x - 23947.7)},
        "side": {"vp": 4, "map": lambda x, y: (x - 16955.2, y + 1414.6)},
        # wall_t 340 = as drawn in the section (VP4 / VP3: inner face 16615, lobby face 16955); the plan (VP1) is 300.
        # The stretch maps the drawn 340 onto the user's wall; 'defaults' below are the suggested inputs.
        "sizes": {"opening_w": 1200, "door_w": 910, "frame_strip": 120, "ffl": 50, "door_h": 2100,
                  "top": 2450, "panel_h": 300, "wall_t": 340, "shaft_w": 1700},
        "defaults": {"wall_t": 300},
        "plan_wall_t": 300,
    },
}
# ---- style 150TH (second example, 14_dwg-read-150TH, sheet A-07.00): stainless cladding, angled jambs in plan.
# Reference points (DWG model mm): SFL y 3728.48 (dims 50 / 2100 / 2300 / 150 and 2550 in VP4 / VP5);
#   typical: VP5 elevation centre x 22193.64 (cladding 21543.64..22843.64 = 1300, door 1100);
#            VP4 section lobby face x 18211.07, shaft face 17911.07 (wall 300); CH 6278.48 = 2550
#   floor 1: VP7 elevation centre x 30624.48 (cladding 1300, door 900); VP6 section lobby face x 27316.97; CH 3550
#   plan (both): VP3 lower lift, door centre y 5093.3, lobby face x 6033.7, shaft face 5633.7 (the jamb block
#            draws a 400 wall: "400 theo chiều dày tường / vách" in CT05); cladding at the lobby face 4363.3..5823.3
#            (1460), landing door frame 4593.3..5593.3 (1000). The plan's widths differ from the elevation
#            (Cần xác nhận lại); the stretch maps them onto the same user sizes, so the family is consistent.
SRC_150 = "14_dwg-read-150TH/geom.txt"
SKIP_DIRECT_150 = {"A-Material", "A-Hidden", "A-Door", "A-Symbol", "A-axis", "A-HATCH", "Defpoints", "A-Wall",
                   "A-Vua trat", "hide"}     # A-Material holds hatch outlines with a stray (0,0) vertex
SKIP_ANY_150 = {"A-Material", "A-Interior", "$0$A-Vua trat", "HATCH", "hide"}   # landing door, hatch outlines
# kept: "$0$A-Wall" = the 20 mm stone on the lobby wall (Z 30..50, ends 2 mm from the box), user check 2026-11-16
SKIP_TOP_150 = {"A$Ccc65afc0", "*U22", "*U26", "*U29", "*U33", "*U35", "*U36"}          # floor finish, hatch blocks
PLAN_150 = {"vp": 3, "map": lambda x, y: (y - 5093.3, x - 6033.7)}
# steel boxes of the plan (CT05), drawn by the nested family AV_TM_ThepHop_<W>x<D> (user 2026-11-16: "the thép hộp
# should be drawn by family ... customizeable by the tool"). Right jamb, drawn coords; mirrored to the left jamb.
# rect = [x0, x1, z0, z1]; anchor = which edge stays put when the size changes (X: "c" centre / "max" outer edge;
# Z: "min" / "max"); size = the size input that sets W (along X) x D (along Z). DWG lines inside the rects are dropped.
BOXES_150 = [
    {"name": "khung_shaft", "rect": [452, 482, -400, -370], "anchor": ["c", "min"], "size": "box_khung"},
    {"name": "khung_corner_shaft", "rect": [670, 700, -400, -370], "anchor": ["max", "min"], "size": "box_khung"},
    {"name": "khung_corner_lobby", "rect": [670, 700, -30, 0], "anchor": ["max", "max"], "size": "box_khung"},
    {"name": "mat", "rect": [700, 730, 0, 60], "anchor": ["max", "min"], "size": "box_mat"},
]
BOX_SIZES_150 = {"box_khung": "30x30", "box_mat": "30x60", "box_tam": "20x60"}
# CT05 notes: 30x30x1mm frame, 30x60x1mm face box; CT06: 20x60x1mm (the panel rails behind the perforated panel)
# head sections (side: rect = [z0, z1, y0, y1], Y from SFL; found as rectangles with both diagonals in 06_profiles):
# in a section a box shows W x D turned: depth (Z) = D, height (Y) = W, e.g. the 30x60 face box = 60 deep x 30 high.
SIDE_BOXES_150 = [
    {"name": "khung_head_shaft", "rect": [-300, -270, 2155, 2185], "anchor": ["min", "min"], "size": "box_khung"},
    {"name": "khung_head_lobby", "rect": [-30, 0, 2155, 2185], "anchor": ["max", "min"], "size": "box_khung"},
    {"name": "khung_lintel_shaft", "rect": [-300, -270, 2270, 2300], "anchor": ["min", "max"], "size": "box_khung"},
    {"name": "khung_lintel_lobby", "rect": [-30, 0, 2270, 2300], "anchor": ["max", "max"], "size": "box_khung"},
    {"name": "mat_head", "rect": [0, 60, 2155, 2185], "anchor": ["min", "min"], "size": "box_mat"},
    {"name": "mat_band", "rect": [0, 60, 2318, 2348], "anchor": ["min", "c"], "size": "box_mat"},
]
SIDE_BOXES_150_T1 = SIDE_BOXES_150 + [
    {"name": "tam_%d" % i, "rect": [0, 60, y, y + 20], "anchor": ["min", "c"], "size": "box_tam"}
    for i, y in enumerate((2358, 2743, 3138))]
REFS.update({
    "150TH": {
        "src": SRC_150,
        "elev": {"vp": 5, "map": lambda x, y: (x - 22193.64, y - 3728.48)},
        "plan": PLAN_150,
        "side": {"vp": 4, "map": lambda x, y: (x - 18211.07, y - 3728.48)},
        "sizes": {"opening_w": 1300, "door_w": 1100, "ffl": 50, "door_h": 2100, "top": 2550, "wall_t": 300,
                  "shaft_w": 2200},
        "drawn": {"plan": {"opening_w": 1460, "door_w": 1000, "wall_t": 400, "rigid": {"X": [[-730, -660], [-482, -452], [452, 482], [660, 730]], "Z": [[-400, -370], [-30, 0]]}}},
        "zone_margin": 1.0, "zone_out": 70.0, "drop_wall_faces": True, "plan_extra": 150.0, "drop_lobby_finish": True,
        "boxes": {"plan": BOXES_150, "side": SIDE_BOXES_150}, "defaults": dict(BOX_SIZES_150),
        "skip_direct": SKIP_DIRECT_150, "skip_any": SKIP_ANY_150, "skip_top": SKIP_TOP_150,
    },
    "150TH_T1": {
        "src": SRC_150,
        "elev": {"vp": 7, "map": lambda x, y: (x - 30624.48, y - 3728.48)},
        "plan": PLAN_150,
        "side": {"vp": 6, "map": lambda x, y: (x - 27316.97, y - 3728.48)},
        "sizes": {"opening_w": 1300, "door_w": 900, "ffl": 50, "door_h": 2100, "top": 3550, "wall_t": 300,
                  "shaft_w": 2200},
        "drawn": {"plan": {"opening_w": 1460, "door_w": 1000, "wall_t": 400, "rigid": {"X": [[-730, -660], [-482, -452], [452, 482], [660, 730]], "Z": [[-400, -370], [-30, 0]]}}},
        "zone_margin": 1.0, "zone_out": 70.0, "drop_wall_faces": True, "plan_extra": 150.0, "drop_lobby_finish": True,
        "boxes": {"plan": BOXES_150, "side": SIDE_BOXES_150_T1}, "defaults": dict(BOX_SIZES_150),
        "skip_direct": SKIP_DIRECT_150, "skip_any": SKIP_ANY_150, "skip_top": SKIP_TOP_150,
    },
})
# lintel (structural opening top) above SFL, from the DWG: typical VP10 2100 + 150 above FFL 50; garbage VP3 outline;
# 150TH VP4 / VP6 head frame 150 above the door (dim 2300 from SFL)
LINTEL = {"TM": 2300, "TMR": 2300, "150TH": 2300, "150TH_T1": 2300}
# keep zone per drawing, family coords: (u0, u1, v0, v1) on the drawing's own 2 axes
def zones(s, margin=30.0, out=60.0):
    # tight: the lobby wall finish beside the jambs, the floor and the ceiling are model elements, not the surround
    hw = s["opening_w"] / 2.0 + margin
    return {"elev": (-hw, hw, s["ffl"] - 5.0, s["top"] + 5.0),                 # (X, Y)
            "plan": (-hw - 30.0 + margin, hw + 30.0 - margin, -s["wall_t"] - 15.0, out),   # (X, Z)
            "side": (-s["wall_t"] - 15.0, out, s["ffl"] - 5.0, s["top"] + 5.0)}  # (Z, Y)

SKIP_TOP = {"CaBin_TM", "EL14", "*U9", "*U53"}          # lift cars, hanger rods above the ceiling
SKIP_DIRECT = {"A-Column", "A- Hoan thien san", "A-Wall", "A_HATCH", "S-Hatch", "S-Wall", "Defpoints",
               "A-Symbol", "A-Vua trat", "A-Door"}       # wall cut outline, floor finish, landing door, hatch lines


def on_wall_face(kind, a, b, wt):
    """Long lines lying on the wall faces of a section (the wall is a Revit element, cut by the section).
    Plans keep their face lines: the line along the shaft face between the steel boxes belongs to the cladding
    frame (user 2026-11-16: "these lines are missing", CHI TIẾT ỐP CỬA)."""
    if kind == "side":
        if abs(a[0] - b[0]) > 0.5 or abs(a[1] - b[1]) < 500.0:
            return False
        return abs(a[0]) < 0.5 or abs(a[0] + wt) < 0.5
    return False


def clip(p, q, z):
    """Liang-Barsky clip of segment p-q to box z=(u0,u1,v0,v1)."""
    u0, u1, v0, v1 = z
    dx, dy = q[0] - p[0], q[1] - p[1]
    t0, t1 = 0.0, 1.0
    for pp, qq in ((-dx, p[0] - u0), (dx, u1 - p[0]), (-dy, p[1] - v0), (dy, v1 - p[1])):
        if abs(pp) < 1e-12:
            if qq < 0:
                return None
            continue
        r = qq / pp
        if pp < 0:
            t0 = max(t0, r)
        else:
            t1 = min(t1, r)
        if t0 > t1:
            return None
    return ((p[0] + t0 * dx, p[1] + t0 * dy), (p[0] + t1 * dx, p[1] + t1 * dy))


def load(src):
    rows = []
    for ln in open(src, encoding="latin-1"):
        p = ln.rstrip("\n").split("|")
        if len(p) < 7:
            continue
        rows.append(dict(vp=int(p[1]), layer=p[2], typ=p[3],
                         pts=[tuple(map(float, q.split(","))) for q in p[4].split(";") if q],
                         top=(p[6].split("/")[1] if p[6] else ""), path=p[6]))
    return rows


def extract(rows_of):
    """rows_of(src) -> rows of one geom.txt (src None = the first DWG)."""
    out = {}
    for lift, ref in REFS.items():
        rows = rows_of(ref.get("src"))
        wt = ref["sizes"]["wall_t"]
        defaults = dict(ref["sizes"])
        defaults.update(ref.get("defaults", {}))
        drawn = ref.get("drawn", {})
        out[lift] = {"sizes": ref["sizes"], "defaults": defaults, "lintel": LINTEL[lift],
                     "drawn_wall_t": {"elev": wt, "plan": drawn.get("plan", {}).get("wall_t", ref.get("plan_wall_t", wt)),
                                      "side": wt},
                     "drawings": {}}
        if drawn:
            out[lift]["drawn"] = drawn         # per-drawing sizes where the DWG draws a view to other sizes
        skip_top = ref.get("skip_top", SKIP_TOP)
        skip_direct = ref.get("skip_direct", SKIP_DIRECT)
        skip_any = ref.get("skip_any", set())
        for kind in ("elev", "plan", "side"):
            bs = dict(ref["sizes"])
            bs.update(drawn.get(kind, {}))
            z = zones(bs, ref.get("zone_margin", 30.0), ref.get("zone_out", 60.0))
            if kind == "plan" and ref.get("plan_extra"):    # stone finish beside the jamb (CT05)
                e = ref["plan_extra"]
                z = dict(z)
                z["plan"] = (z["plan"][0] - e, z["plan"][1] + e, z["plan"][2], z["plan"][3])
            vp, mp = ref[kind]["vp"], ref[kind]["map"]
            segs, seen = [], set()
            for r in rows:
                if r["vp"] != vp or r["typ"].startswith("H:"):
                    continue
                if r["top"] in skip_top:
                    continue
                if r["top"] == "" and r["layer"] in skip_direct:
                    continue
                if r["layer"] in skip_any:
                    continue
                pts = [mp(*q) for q in r["pts"]]
                for i in range(len(pts) - 1):
                    c = clip(pts[i], pts[i + 1], z[kind])
                    if c is None:
                        continue
                    a, b = c
                    if ref.get("drop_wall_faces") and on_wall_face(kind, a, b, bs["wall_t"]):
                        continue
                    if math.hypot(b[0] - a[0], b[1] - a[1]) < 0.8:   # Revit's shortest line is ~0.8 mm
                        continue
                    key = tuple(sorted([(round(a[0], 1), round(a[1], 1)), (round(b[0], 1), round(b[1], 1))]))
                    if key in seen:
                        continue
                    seen.add(key)
                    segs.append([round(a[0], 2), round(a[1], 2), round(b[0], 2), round(b[1], 2), r["layer"], r["top"]])
            merged = merge_collinear(segs)
            if ref.get("drop_wall_faces"):      # again after joining: short DWG pieces make one long face line
                merged = [s for s in merged if not on_wall_face(kind, s[0:2], s[2:4], bs["wall_t"])]
            for b in ref.get("boxes", {}).get(kind, []):     # the box family draws these
                x0, x1, z0, z1 = b["rect"]
                for sx in ((1, -1) if kind == "plan" else (1,)):     # plan boxes on both jambs
                    lo, hi = sorted((sx * x0, sx * x1))
                    ins = lambda u, v: lo - 0.6 <= u <= hi + 0.6 and z0 - 0.6 <= v <= z1 + 0.6
                    merged = [m for m in merged if not (ins(m[0], m[1]) and ins(m[2], m[3]))]
            if kind == "plan" and ref.get("drop_lobby_finish"):
                # stone + mortar lines on the lobby wall beyond the jamb: not part of the surround in the plan
                # (user 2026-11-16, image of the left jamb); d_plan draws the stone as filled regions instead
                ow = bs["opening_w"] / 2.0
                merged = [m for m in merged if not (abs(m[1] - m[3]) < 0.5 and m[1] > 1.0
                                                    and min(abs(m[0]), abs(m[2])) >= ow - 0.5)]
            merged = split_at_box_corners(merged, ref.get("boxes", {}).get(kind, []), kind == "plan")
            out[lift]["drawings"][kind] = merged
        if ref.get("boxes"):
            out[lift]["boxes"] = ref["boxes"]
    return out


def split_at_box_corners(segs, boxes, mirror, near=12.0, end_tol=3.0):
    """Sloped lines passing close by a steel box corner get a vertex at the corner's height (v of the corner).
    The tool stretches only line ends, so a straight line between two far points cut through the box once the
    opening got narrower (150TH inox cladding past the lobby box, user 2026-11-16 "this part is overlapping").
    With the vertex in the stretch zone next to the box, the line keeps its gap to the box at any size."""
    corners = []
    for b in boxes:
        x0, x1, z0, z1 = b["rect"]
        for sx in ((1, -1) if mirror else (1,)):
            for u in (sx * x0, sx * x1):
                for v in (z0, z1):
                    corners.append((u, v))
    out = []
    for s in segs:
        todo, done = [s], []
        while todo:
            m = todo.pop()
            u0, v0, u1, v1 = m[:4]
            du, dv = u1 - u0, v1 - v0
            L = math.hypot(du, dv)
            if abs(du) < 0.5 or abs(dv) < 0.5 or L < 2 * end_tol:     # only sloped lines
                done.append(m)
                continue
            hit = None
            for cu, cv in corners:
                t = (cv - v0) / dv                       # point of the line at the corner's height
                pu = u0 + t * du
                if not (end_tol / L < t < 1 - end_tol / L):
                    continue
                if abs((cu - u0) * dv - (cv - v0) * du) / L < near and abs(pu - cu) > 0.5:
                    hit = (round(pu, 2), round(cv, 2))
                    break
            if hit is None:
                done.append(m)
            else:
                todo.append([u0, v0, hit[0], hit[1], m[4], m[5]])
                todo.append([hit[0], hit[1], u1, v1, m[4], m[5]])
        out.extend(done)
    return out


def merge_collinear(segs, tol=0.3):
    """Join collinear segments that overlap or touch (Revit warns 'lines overlap' otherwise).
    segs: [u0, v0, u1, v1, layer, top]; returns the same shape (layer/top of the first piece)."""
    groups = {}
    for s in segs:
        u0, v0, u1, v1 = s[:4]
        L = math.hypot(u1 - u0, v1 - v0)
        du, dv = (u1 - u0) / L, (v1 - v0) / L
        if du < -1e-9 or (abs(du) < 1e-9 and dv < 0):
            du, dv = -du, -dv
        ang = round(math.degrees(math.atan2(dv, du)) % 180.0, 1)
        off = round((-dv * u0 + du * v0) / tol) * tol      # signed distance of the line from the origin
        groups.setdefault((ang, off), []).append((s, du, dv))
    out = []
    for (ang, off), items in groups.items():
        du, dv = items[0][1], items[0][2]
        iv = []
        for s, _, _ in items:
            t0 = s[0] * du + s[1] * dv
            t1 = s[2] * du + s[3] * dv
            iv.append((min(t0, t1), max(t0, t1), s))
        iv.sort(key=lambda x: x[0])
        cur = list(iv[0])
        for a, b, s in iv[1:]:
            if a <= cur[1] + tol:
                cur[1] = max(cur[1], b)
            else:
                out.append(cur)
                cur = [a, b, s]
        out.append(cur)
    res = []
    for a, b, s in out:
        # rebuild the end points on the line of the first piece
        u0, v0, u1, v1 = s[:4]
        L = math.hypot(u1 - u0, v1 - v0)
        du, dv = (u1 - u0) / L, (v1 - v0) / L
        if du < -1e-9 or (abs(du) < 1e-9 and dv < 0):
            du, dv = -du, -dv
        t0 = u0 * du + v0 * dv
        bu, bv = u0 - t0 * du, v0 - t0 * dv           # foot point of the line (t = 0)
        res.append([round(bu + a * du, 2), round(bv + a * dv, 2), round(bu + b * du, 2), round(bv + b * dv, 2), s[4], s[5]])
    return res


def plot(data, png):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    lifts = list(data)
    fig, axs = plt.subplots(len(lifts), 3, figsize=(18, 7 * len(lifts)))
    for r, lift in enumerate(lifts):
        for c, kind in enumerate(("elev", "plan", "side")):
            ax = axs[r][c]
            for s in data[lift]["drawings"][kind]:
                ax.plot([s[0], s[2]], [s[1], s[3]], lw=0.5, color="k")
            ax.axhline(0, color="r", lw=0.4); ax.axvline(0, color="r", lw=0.4)
            ax.set_aspect("equal")
            ax.set_title("%s %s (%d lines)  axes: %s" % (lift, kind, len(data[lift]["drawings"][kind]),
                                                         {"elev": "X,Y", "plan": "X,Z", "side": "Z,Y"}[kind]))
    fig.savefig(png, dpi=90, bbox_inches="tight")


if __name__ == "__main__":
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    cache = {}

    def rows_of(src):
        path = sys.argv[1] if src is None else os.path.join(here, src)
        if path not in cache:
            cache[path] = load(path)
        return cache[path]
    data = extract(rows_of)
    json.dump(data, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False)
    for lift in data:
        print(lift, {k: len(v) for k, v in data[lift]["drawings"].items()})
    if len(sys.argv) > 3:
        plot(data, sys.argv[3])
