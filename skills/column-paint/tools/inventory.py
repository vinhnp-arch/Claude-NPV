"""Inventory: leaf entities by (innermost block, layer, type), closed-polyline sizes per layer, model extents."""
import ezdxf, sys, collections, logging
logging.getLogger("ezdxf").setLevel(logging.ERROR)
doc = ezdxf.readfile(sys.argv[1])
msp = doc.modelspace()
leaf = collections.Counter(); closed = collections.defaultdict(list); xs = []; ys = []
top = collections.Counter(e.dxftype() + " | " + e.dxf.layer + ((" | " + e.dxf.name) if e.dxftype() == "INSERT" else "") for e in msp)
def walk(ents, parent, depth):
    for e in ents:
        t = e.dxftype()
        try:
            if t == "INSERT":
                if depth < 8: walk(e.virtual_entities(), e.dxf.name, depth + 1)
                continue
            leaf[(parent, e.dxf.layer, t)] += 1
            if t == "LWPOLYLINE" and e.closed:
                p = list(e.vertices_in_wcs()); a = [q[0] for q in p]; b = [q[1] for q in p]
                closed[e.dxf.layer].append((round(max(a) - min(a)), round(max(b) - min(b))))
                xs += [min(a), max(a)]; ys += [min(b), max(b)]
            elif t == "LINE":
                xs += [e.dxf.start.x]; ys += [e.dxf.start.y]
        except Exception:
            pass
walk(msp, "MODEL", 0)
print("TOP-LEVEL model entities:")
for k, n in top.most_common(40): print("  ", n, k)
print("LEAF (block, layer, type):")
for k, n in leaf.most_common(60): print("  ", n, k)
print("CLOSED POLYLINES per layer (count, common sizes):")
for l, v in sorted(closed.items(), key=lambda kv: -len(kv[1]))[:25]:
    print("  ", len(v), l, collections.Counter(tuple(sorted(s)) for s in v).most_common(6))
xs.sort(); ys.sort()
print("extent (2-98%%):", round(xs[len(xs)//50]), round(ys[len(ys)//50]), round(xs[-len(xs)//50]), round(ys[-len(ys)//50]))
print("layouts:", [l.name for l in doc.layouts])
