import csv, math, json, os, sys
mine = list(csv.DictReader(open("marks_all.csv", encoding="utf-8")))
ed = []
for line in open("gcl_edited.csv", encoding="utf-8", errors="replace"):
    p = line.strip().split(",")
    if len(p) >= 5:
        lv = int(p[0][-1]) if p[0].lower().startswith("guong cau loi b") else int((float(p[2]) + 60000) // 189000) + 1
        ed.append(dict(level=lv, x=float(p[2]), y=float(p[3]), rot=float(p[4]) % 360))
changes = []
used = set(); exact = set()
for mi, m in enumerate(mine):
    for i, e in enumerate(ed):
        if i not in used and e["level"] == int(m["level"]) and math.hypot(e["x"] - float(m["x"]), e["y"] - float(m["y"])) < 50 and abs(((e["rot"] - float(m["rot"]) + 180) % 360) - 180) < 2:
            used.add(i); exact.add(mi); break
for mi, m in enumerate(mine):
    if mi in exact: continue
    mx, my, mr = float(m["x"]), float(m["y"]), float(m["rot"])
    best = None
    for i, e in enumerate(ed):
        if i in used or e["level"] != int(m["level"]): continue
        d = math.hypot(e["x"] - mx, e["y"] - my)
        if best is None or d < best[0]: best = (d, i)
    if best and best[0] < 50 and abs(((ed[best[1]]["rot"] - mr + 180) % 360) - 180) < 2:
        used.add(best[1]); continue
    if best and best[0] < 8000:
        e = ed[best[1]]; used.add(best[1])
        dr = ((e["rot"] - mr + 180) % 360) - 180
        changes.append(dict(level=int(m["level"]), kind="moved", id=m["id"], fx=mx, fy=my, tx=e["x"], ty=e["y"], dist=round(best[0] / 1000, 1), drot=round(dr), rot=e["rot"], why=m["why"]))
    else:
        changes.append(dict(level=int(m["level"]), kind="deleted", id=m["id"], fx=mx, fy=my, rot=mr, why=m["why"]))
for i, e in enumerate(ed):
    if i not in used:
        changes.append(dict(level=e["level"], kind="added", id="new", tx=e["x"], ty=e["y"], rot=e["rot"]))
json.dump(changes, open("changes.json", "w"), indent=1)
for lv in range(1, 6):
    cl = [c for c in changes if c["level"] == lv]
    print(f"B{lv}: {len(cl)} changes")
    OX = (lv - 1) * 189000
    for n, c in enumerate(cl, 1):
        if c["kind"] == "moved":
            print(f"  {n}. {c['id']} moved {c['dist']} m to ({(c['tx']-OX)/1000:.1f},{c['ty']/1000:.1f}), rotation change {c['drot']} deg  [{c['why']}]")
        elif c["kind"] == "deleted":
            print(f"  {n}. {c['id']} deleted at ({(c['fx']-OX)/1000:.1f},{c['fy']/1000:.1f})  [{c['why']}]")
        else:
            print(f"  {n}. added at ({(c['tx']-OX)/1000:.1f},{c['ty']/1000:.1f}) rot {c['rot']:.0f}")
