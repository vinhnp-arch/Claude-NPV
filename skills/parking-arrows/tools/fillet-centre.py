"""fillet-centre.py <paint-in.csv> <paint-out.csv> <radius mm>

Centreline paint: every turn becomes ONE fillet of the given radius (user 2026-10-22, 150TH: "turns filleted to 1500").
A turn = a run of arcs / short chords (< 1200 mm) between two straight pieces. The two straights are taken from the
same polyline, or, at a T mouth or a corner drawn as a separate arc, from the straight of another centreline piece
whose line passes the turn's free end (that piece is extended / trimmed to the new tangent point when it ends there).
Jogs between parallel straights (S-bends) and turns whose straights are too short are left as drawn.
Only rows with kind = centre change; boundary rows are copied as they are. Pure Python (no packages).
"""
import csv, math, sys

SRC, DST, R = sys.argv[1], sys.argv[2], float(sys.argv[3])
LONG = 1200.0        # straights at least this long are "real" straights; shorter ones are chords of a turn
FIND_OFF = 300.0     # a foreign straight's line must pass this close to the turn's free end
EXT_MAX = 3500.0     # a foreign piece end may move this far to meet the new tangent point

rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))
fields = list(rows[0].keys()) if rows else ["piece", "kind", "x", "y", "bulge"]
pieces = {}; order = []
for r in rows:
    k = r["piece"]
    if k not in pieces: pieces[k] = {"kind": r["kind"], "v": []}; order.append(k)
    pieces[k]["v"].append([float(r["x"]), float(r["y"]), float(r["bulge"] or 0)])

def sub(a, b): return (a[0] - b[0], a[1] - b[1])
def add(a, b): return (a[0] + b[0], a[1] + b[1])
def mul(a, s): return (a[0] * s, a[1] * s)
def ln(a): return math.hypot(a[0], a[1])
def unit(a): l = ln(a); return (a[0] / l, a[1] / l) if l > 1e-9 else (0.0, 0.0)
def cross(a, b): return a[0] * b[1] - a[1] * b[0]
def dot(a, b): return a[0] * b[0] + a[1] * b[1]
def rot(a, ang): c, s = math.cos(ang), math.sin(ang); return (a[0] * c - a[1] * s, a[0] * s + a[1] * c)

# segments per centre piece: dict(p, q, b)
segs = {}
for k in order:
    if pieces[k]["kind"] != "centre": continue
    v = pieces[k]["v"]
    segs[k] = [{"p": (v[i][0], v[i][1]), "q": (v[i + 1][0], v[i + 1][1]), "b": v[i][2]} for i in range(len(v) - 1)]

def is_long(s): return abs(s["b"]) < 1e-9 and ln(sub(s["q"], s["p"])) >= LONG
def tan_start(s):
    c = unit(sub(s["q"], s["p"])); return rot(c, -2 * math.atan(s["b"])) if abs(s["b"]) > 1e-9 else c
def tan_end(s):
    c = unit(sub(s["q"], s["p"])); return rot(c, 2 * math.atan(s["b"])) if abs(s["b"]) > 1e-9 else c

def foreign_line(pt, tang, own_key):
    """long straight of ANOTHER centre piece whose line passes pt, parallel to tang. -> (key, index, point, dir)"""
    best = None
    for k, ss in segs.items():
        if k == own_key: continue
        for i, s in enumerate(ss):
            if not is_long(s): continue
            d = unit(sub(s["q"], s["p"]))
            if abs(cross(d, tang)) > 0.2: continue
            off = abs(cross(d, sub(pt, s["p"])))
            t = dot(sub(pt, s["p"]), d); L = ln(sub(s["q"], s["p"]))
            if off > FIND_OFF or t < -EXT_MAX or t > L + EXT_MAX: continue
            if best is None or off < best[0]: best = (off, k, i)
    if best is None: return None
    s = segs[best[1]][best[2]]; d = unit(sub(s["q"], s["p"]))
    if dot(d, tang) < 0: d = (-d[0], -d[1])
    return (best[1], best[2], s["p"], d)

def intersect(p1, d1, p2, d2):
    den = cross(d1, d2)
    if abs(den) < 0.17: return None           # (near) parallel: a jog, not a turn
    t = cross(sub(p2, p1), d2) / den
    return add(p1, mul(d1, t))

def fit_foreign(key, idx, T, X):
    """make the foreign straight reach exactly T (extend or trim its end that lies on the X side) when it ends there."""
    s = segs[key][idx]; d = unit(sub(s["q"], s["p"])); L = ln(sub(s["q"], s["p"]))
    tT = dot(sub(T, s["p"]), d); tX = dot(sub(X, s["p"]), d)
    end = "q" if tX > L / 2 else "p"
    is_piece_end = (end == "q" and idx == len(segs[key]) - 1) or (end == "p" and idx == 0)
    if -1 <= tT <= L + 1:
        # T is on the segment: trim only if the piece STOPS between T and X (a stem reaching into the turn)
        tE = L if end == "q" else 0.0
        if is_piece_end and abs(tE - tX) < EXT_MAX and ((tX > tT and tE > tT + 1) or (tX < tT and tE < tT - 1)):
            s[end] = T
        return True
    if not is_piece_end: return False
    if abs((tT - L) if end == "q" else tT) > EXT_MAX: return False
    s[end] = T
    return True

done = 0; kept = 0; notes = []
for k in list(segs.keys()):
    ss = segs[k]
    # turn zones = maximal runs of non-long segments; a run of several arcs with no chord between is split per arc
    zones = []; i = 0
    while i < len(ss):
        if is_long(ss[i]): i += 1; continue
        j = i
        while j + 1 < len(ss) and not is_long(ss[j + 1]): j += 1
        arcs = [m for m in range(i, j + 1) if abs(ss[m]["b"]) > 1e-9]
        if len(arcs) >= 2 and all(abs(ss[m]["b"]) > 1e-9 for m in range(i, j + 1)):
            zones += [(m, m) for m in range(i, j + 1)]
        else:
            zones.append((i, j))
        i = j + 1
    new = list(ss); repl = []
    for (i, j) in zones:
        turn = sum(4 * math.atan(ss[m]["b"]) for m in range(i, j + 1) if abs(ss[m]["b"]) > 1e-9)
        dir_in, dir_out = tan_start(ss[i]), tan_end(ss[j])
        turn_tot = math.atan2(cross(dir_in, dir_out), dot(dir_in, dir_out))
        if abs(turn_tot) < math.radians(10): continue
        P0, P1 = ss[i]["p"], ss[j]["q"]
        # line before the turn
        if i > 0 and is_long(ss[i - 1]): A = ("own", ss[i - 1]["p"], unit(sub(ss[i - 1]["q"], ss[i - 1]["p"])))
        else:   # piece end, or next to another arc: the straight of another centreline piece
            f = foreign_line(P0, dir_in, k); A = ("for", f) if f else None
        if j < len(ss) - 1 and is_long(ss[j + 1]): B = ("own", ss[j + 1]["p"], unit(sub(ss[j + 1]["q"], ss[j + 1]["p"])))
        else:
            f = foreign_line(P1, dir_out, k); B = ("for", f) if f else None
        if A is None or B is None:
            kept += 1; notes.append("left as drawn (no straight on one side) at %.0f,%.0f" % P0); continue
        pA, dA = (A[1], A[2]) if A[0] == "own" else (A[1][2], A[1][3])
        pB, dB = (B[1], B[2]) if B[0] == "own" else (B[1][2], B[1][3])
        X = intersect(pA, dA, pB, dB)
        if X is None:
            kept += 1; notes.append("left as drawn (jog between parallel straights) at %.0f,%.0f" % P0); continue
        th = math.atan2(cross(dA, dB), dot(dA, dB))
        t = R * math.tan(abs(th) / 2)
        T1 = add(X, mul(dA, -t)); T2 = add(X, mul(dB, t))
        ok = True
        if A[0] == "own":
            if dot(sub(T1, ss[i - 1]["p"]), dA) < 50: ok = False
        if B[0] == "own":
            if dot(sub(ss[j + 1]["q"], T2), dB) < 50: ok = False
        if ok and A[0] == "for": ok = fit_foreign(A[1][0], A[1][1], T1, X)
        if ok and B[0] == "for": ok = fit_foreign(B[1][0], B[1][1], T2, X)
        if not ok:
            kept += 1; notes.append("left as drawn (straight too short for R%.0f) at %.0f,%.0f" % (R, P0[0], P0[1])); continue
        bul = math.tan(th / 4)
        repl.append((i, j, T1, T2, bul)); done += 1
    for (i, j, T1, T2, bul) in sorted(repl, reverse=True):
        if i > 0 and is_long(new[i - 1]): new[i - 1] = dict(new[i - 1], q=T1)
        if j < len(new) - 1 and is_long(new[j + 1]): new[j + 1] = dict(new[j + 1], p=T2)
        new[i:j + 1] = [{"p": T1, "q": T2, "b": bul}]
    segs[k] = new

# zone pieces built from arcs only must chain: snap consecutive segment ends together
for k, ss in segs.items():
    for m in range(len(ss) - 1):
        if ln(sub(ss[m]["q"], ss[m + 1]["p"])) > 1: ss[m + 1] = dict(ss[m + 1], p=ss[m]["q"])

with open(DST, "w", newline="", encoding="utf-8") as fo:
    w = csv.writer(fo, quoting=csv.QUOTE_ALL); w.writerow(["piece", "kind", "x", "y", "bulge"])
    for k in order:
        if k in segs:
            ss = segs[k]
            for s in ss: w.writerow([k, "centre", round(s["p"][0], 1), round(s["p"][1], 1), round(s["b"], 8)])
            w.writerow([k, "centre", round(ss[-1]["q"][0], 1), round(ss[-1]["q"][1], 1), 0])
        else:
            for v in pieces[k]["v"]: w.writerow([k, pieces[k]["kind"], v[0], v[1], v[2]])
print("centreline turns: %d filleted to R%.0f, %d left as drawn" % (done, R, kept))
for n in notes: print("  CHECK centreline turn " + n)
