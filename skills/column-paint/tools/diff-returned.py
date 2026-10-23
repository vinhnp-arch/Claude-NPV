"""Compare the user's corrected marks with ours: which columns/faces/tags were deleted, added or renumbered.
Usage: python diff-returned.py <edited.dxf> <our analysis.json> [out diff.json]
(edited.dxf = model-only DXF of the DWG the user sent back; analysis.json = from the run's -outDir)"""
import ezdxf, json, math, collections, logging, sys
logging.getLogger("ezdxf").setLevel(logging.ERROR)
doc = ezdxf.readfile(sys.argv[1])
msp = doc.modelspace()
ours = json.load(open(sys.argv[2], encoding="utf-8"))
out_json = sys.argv[3] if len(sys.argv) > 3 else "diff.json"

# where are the marks now? (inside "son cot ham N", or exploded into model space)
tri, tags, where = [], [], collections.Counter()
def walk(ents, chain, d):
    for e in ents:
        if e.dxftype() != "INSERT":
            continue
        n = e.dxf.name
        if n == "son cot tam giac":
            m = e.matrix44(); tip = m.transform((0, 0, 0)); back = m.transform((0, -404, 0))
            tri.append((tip.x, tip.y, math.degrees(math.atan2(tip.y - back.y, tip.x - back.x)) % 360)); where[" > ".join(chain) or "MODEL"] += 1
        elif n == "son cot ten":
            a = {x.dxf.tag: x.dxf.text for x in getattr(e, "attribs", [])}
            p = e.dxf.insert
            tags.append((p.x, p.y, a.get("KHU", "?"), a.get("SO", "?"))); where[" > ".join(chain) or "MODEL"] += 1
        elif d < 3:
            walk(e.virtual_entities(), chain + [n], d + 1)
walk(msp, [], 0)
print("found: triangles %d (ours %d), tags %d (ours %d)" % (len(tri), len(ours["tris"]), len(tags), len(ours["tags"])))
print("containers:", dict(where))
print("son cot ham * inserts:", sum(1 for e in msp.query("INSERT") if e.dxf.name.startswith("son cot ham")))

# match tags by position
def near(a, b, tol=5): return abs(a[0] - b[0]) < tol and abs(a[1] - b[1]) < tol
kept_tags, gone_tags = [], []
for t in ours["tags"]:
    m = [u for u in tags if near((t["x"], t["y"]), u, 50)]
    (kept_tags if m else gone_tags).append(t)
moved = [u for u in tags if not any(near((t["x"], t["y"]), u, 50) for t in ours["tags"])]
print("tags kept %d, deleted %d, new/moved %d" % (len(kept_tags), len(gone_tags), len(moved)))
for u in moved: print("   new/moved tag at", round(u[0]), round(u[1]), u[2], u[3])
ren = []
for t in kept_tags:
    u = [u for u in tags if near((t["x"], t["y"]), u, 50)][0]
    if (u[2], u[3]) != (t["khu"], t["so"]): ren.append((t["so"], u[2] + " " + u[3]))
print("renumbered:", ren[:20], "..." if len(ren) > 20 else "")

# triangles per column
cols = ours["cols"]
def col_of(x, y):
    best = None
    for i, c in enumerate(cols):
        b = c["b"]; d = math.hypot(max(b[0] - x, 0, x - b[2]), max(b[1] - y, 0, y - b[3]))
        if d < 800 and (best is None or d < best[0]): best = (d, i)
    return best[1] if best else None
FACE = {180.0: "E", 0.0: "W", 270.0: "N", 90.0: "S"}
user_faces = collections.defaultdict(set); stray = []
for x, y, a in tri:
    i = col_of(x, y)
    f = min(FACE, key=lambda k: abs(((k - a + 180) % 360) - 180))
    if i is None: stray.append((round(x), round(y), round(a)))
    else: user_faces[i].add(FACE[f])
our_faces = {i: set(c["faces"]) for i, c in enumerate(cols)}
gone_cols, partial, added = [], [], []
for i, c in enumerate(cols):
    o, u = our_faces[i], user_faces.get(i, set())
    if o and not u: gone_cols.append(i)
    elif o - u: partial.append((i, sorted(o - u)))
    if u - o: added.append((i, sorted(u - o)))
print("columns fully removed:", len(gone_cols), " faces removed on kept columns:", len(partial), " faces added:", len(added), " stray triangles:", len(stray))
json.dump({"gone_cols": gone_cols, "partial": partial, "added": added, "stray": stray,
           "gone_tags": [t["so"] for t in gone_tags]}, open(out_json, "w"))
for i in gone_cols:
    b = cols[i]["b"]; tg = cols[i]["tag"]
    print("  REMOVED col", tg, [round(v) for v in b], "%dx%d" % (b[2] - b[0], b[3] - b[1]), "faces were", cols[i]["faces"])
for i, f in partial:
    b = cols[i]["b"]; print("  FACES REMOVED", cols[i]["tag"], [round(v) for v in b], f)
for i, f in added:
    b = cols[i]["b"]; print("  FACES ADDED", cols[i]["tag"], [round(v) for v in b], f)
for s in stray: print("  STRAY triangle", s)
