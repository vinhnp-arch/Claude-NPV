# -*- coding: utf-8 -*-
"""Offline (Python 3.12): note bubbles, leaders, level marks and the note list of the DWG layout
'CT Thang May CT1' -> family coordinates -> 12_notes.json.

Input: 01_dwg-read/notes.txt (notes.lsp: LEADER vertices, INSERT + attributes, MTEXT) and
01_dwg-read/vp_dims.txt (viewports). Each detail viewport is a zoom of the same model line work as its 1:25 view,
so the same maps as 05_extract_profiles.py apply.
Output per lift: notes[view] = [{"n", "at": [u, v], "tip": [u, v]}], levels[view] = [{"text", "y"}],
legend = {n: text}. (u, v) are the drawing's own axes: elev (X, Y), plan (X, Z), side (Z, Y); Y from SFL.
Usage: python 11_extract_notes.py <notes.txt> <vp_dims.txt> <out.json>
"""
import sys, json, math, re, os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import importlib.util
spec = importlib.util.spec_from_file_location("xp", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                 "05_extract_profiles.py"))
xp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(xp)

# viewport index (order of vp_dims.txt, the full-sheet viewport skipped) -> (lift, view key, drawing kind)
VP_VIEW = {11: ("TM", "elev", "elev"), 12: ("TM", "plan", "plan"), 10: ("TM", "side", "side"),
           7: ("TM", "d_elev", "elev"), 9: ("TM", "d_side", "side"), 6: ("TM", "d_plan", "plan"),
           5: ("TMR", "elev", "elev"), 1: ("TMR", "plan", "plan"), 4: ("TMR", "side", "side"),
           3: ("TMR", "d_side", "side"), 2: ("TMR", "d_plan", "plan")}
# note list columns on the sheet (paper x) and which lift they belong to (by paper y)
LEGEND_X = (675.0, 690.0)


def decode(s):
    s = re.sub(r"\\U\+([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), s)
    s = s.replace("\\P", " ").replace("{", "").replace("}", "")
    s = re.sub(r"\\[A-Za-z][^;]*;", "", s)
    return re.sub(r"\s+", " ", s).strip()


def load_vps(path):
    vps = []
    for ln in open(path, encoding="latin-1"):
        p = ln.rstrip("\n").split("|")
        if p[0] != "VP":
            continue
        cx, cy = map(float, p[1].split(",")); w, h = float(p[2]), float(p[3])
        vx, vy = map(float, p[4].split(",")); vh = float(p[5])
        if w > 1000:
            continue
        vps.append((cx, cy, w, h, vx, vy, vh / h))
    return vps


def vp_of(vps, pt, pad=2.0):
    best = None
    for i, v in enumerate(vps):
        if abs(pt[0] - v[0]) <= v[2] / 2 + pad and abs(pt[1] - v[1]) <= v[3] / 2 + pad:
            # smallest viewport wins (a detail drawn over its 1:25 view's window on paper does not happen here,
            # but keep it deterministic)
            if best is None or v[2] * v[3] < vps[best][2] * vps[best][3]:
                best = i
    return best


def to_model(v, p):
    cx, cy, w, h, vx, vy, s = v
    return (vx + (p[0] - cx) * s, vy + (p[1] - cy) * s)


def main(notes_path, vps_path, out_path):
    vps = load_vps(vps_path)
    leaders, bubbles, levels, mtexts = [], [], [], []
    for ln in open(notes_path, encoding="latin-1"):
        p = ln.rstrip("\n").split("|")
        if p[0] == "LEADER":
            pts = [tuple(map(float, q.split(","))) for q in p[2].split(";") if q]
            leaders.append(pts)
        elif p[0] == "INS":
            pos = tuple(map(float, p[2].split(",")))
            attrs = dict(a.split("=", 1) for a in p[4].split(";") if "=" in a)
            if "GHICHULOPTHO" in attrs:
                bubbles.append((pos, int(attrs["GHICHULOPTHO"])))
            elif p[1] == "A$C715E008F":
                vals = [decode(v) for v in p[4].split(";") if "=" in v]
                levels.append((pos, [v.split("=", 1)[1] for v in vals if v.split("=", 1)[1]]))
        elif p[0] == "MT":
            pos = tuple(map(float, p[1].split(",")))
            mtexts.append((pos, decode(p[2])))
    out = {}
    for lift in xp.REFS:
        out[lift] = {"notes": {}, "levels": {}, "legend": {}}
    used = set()
    for pos, n in bubbles:
        if LEGEND_X[0] <= pos[0] <= LEGEND_X[1] or pos[0] > 700:
            continue
        # leader: the one with a vertex closest to the bubble; its first vertex is the arrow tip
        best, bd = None, 1e9
        for li, pts in enumerate(leaders):
            d = min(math.hypot(q[0] - pos[0], q[1] - pos[1]) for q in pts)
            if d < bd:
                best, bd = li, d
        # leaders end on the bubble's edge: 6.0 mm from the insertion point for side bubbles, 3.9 above / below
        tip = leaders[best][0] if best is not None and bd < 8.0 else None
        i = vp_of(vps, tip or pos, pad=4.0)
        if i not in VP_VIEW:
            out.setdefault("_skipped_bubbles", []).append({"n": n, "paper": pos, "vp": i})
            continue
        lift, key, kind = VP_VIEW[i]
        mp = xp.REFS[lift][kind]["map"]
        at = mp(*to_model(vps[i], pos))
        rec = {"n": n, "at": [round(at[0], 1), round(at[1], 1)], "leader_gap_mm": round(bd, 1)}
        if tip:
            t = mp(*to_model(vps[i], tip))
            rec["tip"] = [round(t[0], 1), round(t[1], 1)]
            used.add(best)
        out[lift]["notes"].setdefault(key, []).append(rec)
    for pos, texts in levels:
        # level marks stand 25-30 mm left of their viewport: take the nearest viewport box (max 60 mm away)
        i, best = None, 60.0
        for k, v in enumerate(vps):
            dx = max(0.0, abs(pos[0] - v[0]) - v[2] / 2)
            dy = max(0.0, abs(pos[1] - v[1]) - v[3] / 2)
            if math.hypot(dx, dy) < best:
                i, best = k, math.hypot(dx, dy)
        if i not in VP_VIEW:
            continue
        lift, key, kind = VP_VIEW[i]
        mp = xp.REFS[lift][kind]["map"]
        m = to_model(vps[i], pos)
        u, v = mp(*m)
        y = v if kind in ("elev", "side") else None
        out[lift]["levels"].setdefault(key, []).append({"texts": texts, "y": round(y, 1) if y is not None else None,
                                                        "u": round(u, 1)})
    # legend: list bubbles (paper x 675..690) + the MTEXT on the same row; typical rows are on the upper half
    for pos, n in bubbles:
        if not (LEGEND_X[0] <= pos[0] <= LEGEND_X[1]):
            continue
        lift = "TM" if pos[1] > 300 else "TMR"
        row = [t for (q, t) in mtexts if 682 <= q[0] <= 700 and abs(q[1] - pos[1]) < 4.0]
        if row:
            out[lift]["legend"][str(n)] = row[0]
    out["_unused_leaders"] = len(leaders) - len(used)
    # same text under two numbers = probably a drawing slip: flag it, never fix it
    for lift in xp.REFS:
        seen = {}
        for n, t in out[lift]["legend"].items():
            seen.setdefault(t, []).append(n)
        dup = [ns for ns in seen.values() if len(ns) > 1]
        if dup:
            out[lift]["legend_check"] = "Cần xác nhận lại: same text for notes %s" % ", ".join("/".join(sorted(d)) for d in dup)
    json.dump(out, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for lift in xp.REFS:
        print(lift, {k: len(v) for k, v in out[lift]["notes"].items()},
              {k: len(v) for k, v in out[lift]["levels"].items()}, "legend", sorted(out[lift]["legend"]))


if __name__ == "__main__":
    main(*sys.argv[1:4])
