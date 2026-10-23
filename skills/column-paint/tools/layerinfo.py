"""What does one layer contain inside a window? Usage: layerinfo.py dxf "layer" x0,y0,x1,y1"""
import ezdxf, logging, collections, sys, math
logging.getLogger("ezdxf").setLevel(logging.ERROR)
doc = ezdxf.readfile(sys.argv[1]); LAY = sys.argv[2]
x0, y0, x1, y1 = [float(v) for v in sys.argv[3].split(",")]
sizes = collections.Counter(); types = collections.Counter(); L = 0.0; mins = []
def walk(ents, d):
    global L
    for e in ents:
        t = e.dxftype()
        try:
            if t == "INSERT":
                if d < 8: walk(e.virtual_entities(), d + 1)
                continue
            if e.dxf.layer != LAY: continue
            if t == "LWPOLYLINE":
                p = list(e.vertices_in_wcs()); xs = [q[0] for q in p]; ys = [q[1] for q in p]
                if not (x0 < min(xs) < x1 and y0 < min(ys) < y1): continue
                sizes[(round(max(xs) - min(xs)), round(max(ys) - min(ys)), bool(e.closed))] += 1
                mins.append((round(min(xs)), round(min(ys)))); types[t] += 1
                L += sum(math.dist(p[i][:2], p[i + 1][:2]) for i in range(len(p) - 1)) / 1000
            elif t == "LINE":
                if x0 < e.dxf.start.x < x1 and y0 < e.dxf.start.y < y1:
                    L += e.dxf.start.distance(e.dxf.end) / 1000; types[t] += 1
            else:
                types[t] += 1
        except Exception:
            pass
walk(doc.modelspace(), 0)
print("types", dict(types), " length m", round(L))
print("polylines (w,h,closed):", sizes.most_common(12))
print("some polyline min corners:", sorted(mins)[:10])
