"""
aca-walls-from-pdf.py - read AutoCAD Architecture walls back from a colour-coded PDF plot (skill column-paint).

Why: AEC_WALL objects are not written to DXF, and on some drawings -EXPORTTOAUTOCAD writes no file in the core
console (150TH B3, 2026-10-20). The core console CAN plot them, so run-column-paint.ps1 plots a scratch copy in which
the layers holding AEC walls are magenta (colour 6) and everything else grey (8), with no plot style, Fit, Center,
"ISO full bleed A0" landscape, window = the analysis area. This script turns the magenta strokes back into
model-space segments for analyse.py --extra-walls.

Usage: python aca-walls-from-pdf.py <plot.pdf> <x0,y0,x1,y1 plot window> <out.csv> [<model.dxf for big-arc filter>]
Output CSV: x0,y0,x1,y1,kind  (kind = wall). Read-only on the drawing.
Filters: curves are skipped (walls are straight); isolated short pieces are skipped; pieces lying on big arcs/circles
(r > 3 m, e.g. fire-hose reach circles with an explicit magenta colour) found in the DXF are skipped.
Checked on 150TH B3: plotted columns land within ~6 mm of their DXF positions.
"""
import sys, collections, csv, math
import pymupdf

pdf, win, out = sys.argv[1], [float(v) for v in sys.argv[2].split(",")], sys.argv[3]
page = pymupdf.open(pdf)[0]
PW, PH = page.rect.width, page.rect.height             # points
MM = 72 / 25.4
ww, wh = win[2] - win[0], win[3] - win[1]
s = min(PW / MM / ww, PH / MM / wh)                     # paper mm per model mm (Fit)
offx = (PW / MM - ww * s) / 2; offy = (PH / MM - wh * s) / 2   # Center


def to_model(p):
    return (win[0] + (p.x / MM - offx) / s, win[3] - (p.y / MM - offy) / s)


segs = []
for d in page.get_drawings():
    c = d.get("color") or d.get("fill")
    if not c or not (c[0] > 0.9 and c[1] < 0.1 and c[2] > 0.9):
        continue                                        # magenta only
    for it in d["items"]:
        if it[0] == "l":
            segs.append((to_model(it[1]), to_model(it[2])))
        elif it[0] == "re":
            r = it[1]; q = [pymupdf.Point(r.x0, r.y0), pymupdf.Point(r.x1, r.y0), pymupdf.Point(r.x1, r.y1), pymupdf.Point(r.x0, r.y1)]
            segs += [(to_model(q[i]), to_model(q[(i + 1) % 4])) for i in range(4)]
        elif it[0] == "qu":
            q = it[1]; pts = [q.ul, q.ur, q.lr, q.ll]
            segs += [(to_model(pts[i]), to_model(pts[(i + 1) % 4])) for i in range(4)]
n_all = len(segs)

# isolated short pieces (stray dashes): neither end touches another piece
grid = collections.defaultdict(list)
for i, (a, b) in enumerate(segs):
    for p in (a, b):
        grid[(round(p[0] / 20), round(p[1] / 20))].append(i)
def touches(i, p):
    gx, gy = round(p[0] / 20), round(p[1] / 20)
    return any(j != i for dx in (-1, 0, 1) for dy in (-1, 0, 1) for j in grid.get((gx + dx, gy + dy), []))
segs = [(a, b) for i, (a, b) in enumerate(segs) if math.dist(a, b) >= 2500 or touches(i, a) or touches(i, b)]

# pieces on big arcs / circles of the drawing
if len(sys.argv) > 4:
    import ezdxf, logging
    logging.getLogger("ezdxf").setLevel(logging.ERROR)
    arcs = []
    def walk(ents, dd):
        for e in ents:
            try:
                if e.dxftype() == "INSERT":
                    if dd < 8:
                        walk(e.virtual_entities(), dd + 1)
                elif e.dxftype() in ("CIRCLE", "ARC") and e.dxf.radius > 3000:
                    arcs.append((e.dxf.center.x, e.dxf.center.y, e.dxf.radius))
            except Exception:
                pass
    walk(ezdxf.readfile(sys.argv[4]).modelspace(), 0)
    on_arc = lambda p: any(abs(math.dist(p, (cx, cy)) - r) < 250 for cx, cy, r in arcs)
    segs = [(a, b) for a, b in segs if not (on_arc(a) and on_arc(b))]

with open(out, "w", newline="") as f:
    w = csv.writer(f); w.writerow(["x0", "y0", "x1", "y1", "kind"])
    for a, b in segs:
        w.writerow([round(a[0], 1), round(a[1], 1), round(b[0], 1), round(b[1], 1), "wall"])
print("ACAPDF: scale 1:%.1f, %d magenta pieces, %d kept as walls -> %s" % (1 / s, n_all, len(segs), out))
