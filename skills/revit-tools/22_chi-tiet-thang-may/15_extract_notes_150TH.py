# -*- coding: utf-8 -*-
"""Offline (Python 3.12): leader notes of the 150TH DWG (layout 'CHI TIET CHUNG', sheet A-07.00) -> 12_notes.json.

A-07.00 writes each note as text + leader(s) (no numbered bubbles, no note list, no level-mark blocks).
Only views the tool builds are read: VP5 typical elevation, VP11 CHI TIẾT 08 (floor-1 head section).
Leaders with 2 vertices are detail-callout / section-mark leaders and are skipped.
VP9 MẶT CẮT 03 / VP8 call panel / CHI TIẾT 09 (paper) are not built by the tool: their notes are not read.
Output per style: notes[view] = [{"text", "at": [u, v], "tips": [[u, v], ...]}] in DWG family coords
(elev (X, Y), side (Z, Y), Y from SFL); the 150TH entries of 12_notes.json are replaced, TM / TMR are kept.
Usage: python 15_extract_notes_150TH.py   (reads 14_dwg-read-150TH/anno.txt + layouts.txt)
"""
import io, json, math, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "14_dwg-read-150TH")
SFL = 3728.48
# vp -> (style, view key, map model (x, y) -> drawing (u, v)); same reference points as 05_extract_profiles.py
VIEW = {5: ("150TH", "elev", lambda x, y: (x - 22193.64, y - SFL)),
        11: ("150TH_T1", "d_side", lambda x, y: (x - 27316.97, y - SFL))}
TITLE_H = 3.0          # paper text height of view titles / scales (notes are 2.2)


def dec(s):
    s = re.sub(r"\\U\+([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), s)
    s = s.replace("\\P", " ").replace("{", "").replace("}", "")
    s = re.sub(r"\\[A-Za-z][^;]*;", "", s)
    return re.sub(r"\s+", " ", s).strip()


def main():
    vps = {}
    for l in open(os.path.join(SRC, "layouts.txt")):
        if l.startswith("VP|CHI TIET CHUNG"):
            p = l.split("|")
            cx, cy = map(float, p[2].split(",")); w, h = float(p[3]), float(p[4])
            mx, my = map(float, p[5].split(",")); i = int(p[8])
            if i > 1:
                vps[i] = (cx, cy, w, h, mx, my, float(p[6]) / h)

    def gap(i, q):
        cx, cy, w, h = vps[i][:4]
        return max(0.0, abs(q[0] - cx) - w / 2) + max(0.0, abs(q[1] - cy) - h / 2)

    def vp_of(q, pad):
        c = sorted((gap(i, q), vps[i][2] * vps[i][3], i) for i in vps if gap(i, q) <= pad)
        return c[0][2] if c else None

    def fam(i, q):
        cx, cy, w, h, mx, my, s = vps[i]
        return VIEW[i][2](mx + (q[0] - cx) * s, my + (q[1] - cy) * s)

    leaders, texts = [], []
    for l in io.open(os.path.join(SRC, "anno.txt"), encoding="latin-1"):
        p = l.rstrip("\n").split("|")
        if p[0] != "CHI TIET CHUNG":
            continue
        if p[1] == "LEADER":
            pts = [tuple(map(float, q.split(","))) for q in p[3].split(";") if q]
            if len(pts) >= 3:
                leaders.append(pts)
        elif p[1] == "MT" and float(p[3]) < TITLE_H:
            t = dec(p[4])          # anno.txt is ANSI (cp1252 accents + \U+ codes for the rest)
            if not t.startswith("TL:"):
                texts.append((tuple(map(float, p[2].split(","))), t))
    out = {}
    used = set()
    for k, (q, t) in enumerate(texts):
        tips = []
        for li, pts in enumerate(leaders):
            if math.hypot(pts[-1][0] - q[0], pts[-1][1] - q[1]) < 13.0 and li not in used:
                # the leader's last vertex sits at the text; keep it for the text it is closest to
                best = min(range(len(texts)), key=lambda j: math.hypot(pts[-1][0] - texts[j][0][0],
                                                                        pts[-1][1] - texts[j][0][1]))
                if best == k:
                    tips.append(pts[0])
                    used.add(li)
        i = vp_of(tips[0] if tips else q, 3.0)
        if i not in VIEW:
            continue
        style, key, _ = VIEW[i]
        at = fam(i, q)
        rec = {"text": t, "at": [round(at[0], 1), round(at[1], 1)],
               "tips": [[round(v, 1) for v in fam(i, tp)] for tp in tips]}
        out.setdefault(style, {"notes": {}, "levels": {}, "legend": {}})["notes"].setdefault(key, []).append(rec)
    # CT05 "CHI TIẾT ỐP CỬA THANG MÁY" is drawn in model space (layout viewport VP2, 1:5), turned 90 degrees: wall depth
    # along x (shaft face x 8584.06, lobby face 8984.06), left jamb along y (lobby box 15108.94..15138.94 = X -730..-700).
    # The tool's d_plan shows the RIGHT jamb upright: X = 15838.94 - y (mirror), Z = x - 8984.06. The DWG texts run
    # along the wall depth; turned upright they would overlap, so they are stacked beside the jamb in the lobby (rows
    # of 25 mm = 5 mm paper at 1:5), each keeping its DWG leader tips.
    ct05 = []
    for l in io.open(os.path.join(SRC, "anno.txt"), encoding="latin-1"):
        p = l.rstrip("\n").split("|")
        if p[0] != "Model":
            continue
        if p[1] == "MT" and float(p[3]) < 12.0:
            q = tuple(map(float, p[2].split(",")))
            if 8900 < q[0] < 9200 and 14990 < q[1] < 15400:
                ct05.append([q, dec(p[4]), []])
        elif p[1] == "LEADER":
            pts = [tuple(map(float, s.split(","))) for s in p[3].split(";") if s]
            if 8350 < pts[0][0] < 9300 and 14900 < pts[0][1] < 15500:
                ct05.append(("L", pts))
    texts5 = [c for c in ct05 if c[0] != "L"]
    for c in ct05:
        if c[0] == "L":
            end = c[1][-1]
            best = min(texts5, key=lambda t: math.hypot(t[0][0] - end[0], t[0][1] - end[1]))
            best[2].append(c[1][0])
    m5 = lambda x, y: (round(15838.94 - y, 1), round(x - 8984.06, 1))
    # text places as in the user's CT05 (image sent 2026-11-16): notes on the opening side, wrapped ~27 mm,
    # "Ốp đá" bottom right. at_edge = [X from the opening edge (cladding edge at the lobby face), Z] in mm, unstretched
    LAYOUT = {u"Hệ khung": ([-209.0, -44.0], 27.0), u"Ốp inox": ([-209.0, 8.0], 27.0),
              u"Thép hộp": ([-209.0, 91.0], 40.0), u"Ốp đá": ([77.0, 91.0], 40.0)}
    # notes naming a steel box size follow the box inputs (the nested box family's size), e.g. 30x60 -> box_mat
    SIZE_KEY = {u"Hệ khung": "box_khung", u"Thép hộp": "box_mat"}
    for k, (q, t, tips) in enumerate(texts5):
        lay = [v for key, v in LAYOUT.items() if t.startswith(key)]
        sk = [v for key, v in SIZE_KEY.items() if t.startswith(key)]
        rec = {"text": t, "tips": [list(m5(*tp)) for tp in tips], "dwg_at": list(m5(*q))}
        if sk:
            rec["size_key"] = sk[0]
        if lay:
            rec["at_edge"], rec["width_mm"] = lay[0]
        else:
            rec["at"] = [780.0, 95.0 + 25.0 * k]
        for style in ("150TH", "150TH_T1"):
            out.setdefault(style, {"notes": {}, "levels": {}, "legend": {}})["notes"].setdefault("d_plan", []).append(rec)
    path = os.path.join(HERE, "12_notes.json")
    data = json.load(io.open(path, encoding="utf-8"))
    for style in ("150TH", "150TH_T1"):
        data[style] = out.get(style, {"notes": {}, "levels": {}, "legend": {}})
        data[style]["source"] = "CHI TIET CHUNG THANG MAY 150TH.dwg, A-07.00 (15_extract_notes_150TH.py)"
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=1))
    for style in ("150TH", "150TH_T1"):
        for key, items in data[style]["notes"].items():
            for it in items:
                print(style, key, len(it["tips"]), it.get("at", it.get("at_edge")), it["text"])
    print("leaders not matched:", len(leaders) - len(used))


if __name__ == "__main__":
    main()
