r"""
01_pdf_qc.py - QC check of drawing PDFs (skill architecture-cad, section 11_pdf-qc). READ-ONLY on the PDFs.

Checks every page of one PDF or a folder of PDFs (AutoCAD plots and Revit exports) against the office standard:
  A. Print setup     paper size / orientation, mixed sizes, blank pages, ink at the paper edge, fonts (Arial only,
                     embedded, no TCVN3/VNI), mono pages (the office CTB prints in colour), pages with no text layer,
                     PDF comments left in, PDF layers switched off, Autodesk student-version stamp.
  B. Title block     sheet number per page, duplicates, missing numbers, gaps, number vs file name / bookmark,
                     title-block text that differs from the rest of the set, bilingual titles TL : 1/xx + SCALE : 1/xx,
                     scale in the office list, drawing list vs actual sheets.
  C. Content (auto)  overlapping text, placeholder / leftover text, DRAFT stamps. Renders each page + a title-block
                     crop to PNG for the agent's visual review.

Usage (Python 3.12 by full path, NO -I):
  python 01_pdf_qc.py -pdf <file.pdf | folder> -outDir <new folder> [-list <drawing list .xlsx/.csv/.txt>]
                      [-paper A1] [-source auto|cad|revit]
  python 01_pdf_qc.py -outDir <same folder> -merge <visual.json>      # add the agent's visual findings, rebuild xlsx
  python 01_pdf_qc.py -zoom <file.pdf> -page <n> -rect x0,y0,x1,y1 -out <png> [-dpi 200]   # mm from top-left

Output in -outDir: qc_report.xlsx (Summary / Issues / Sheets), qc.json, pages\pNNN_<file>.png, pages\pNNN_<file>_tb.png
The PDFs are only opened for reading; nothing is ever saved back to them.
"""
import argparse, collections, datetime, difflib, json, os, re, statistics, sys

import numpy as np
import pymupdf

MM = 72 / 25.4                                   # points per mm
ISO = {"A0": (841, 1189), "A1": (594, 841), "A2": (420, 594), "A3": (297, 420), "A4": (210, 297)}
SIZE_TOL = 2.0                                   # mm
SCALES = [5, 10, 20, 25, 50, 75, 100, 150, 200, 250, 500]   # office-standard.md
REVIT_NO = re.compile(r"\b(ACD|AFF|AC|AS|AF)\.(\d{2})\.(\d{2,3})\b")   # revit-tools references/02_naming.md
TL_RE = re.compile(r"(?:\bTL|T[ỉỷiyỈỶ]\s+l[ệe]|T[ỈỶ]\s+L[Ệ])\s*:?\s*1\s*[/:]\s*(\d+)\b")   # 'TL: 1:50', 'Tỉ lệ 1/200' (CT1)
SC_RE = re.compile(r"\bSCALE\s*:?\s*1\s*[/:]\s*(\d+)\b", re.I)
ARIAL = re.compile(r"^Arial(MT)?([-,].*)?$|^Arial-(Bold|Italic|BoldItalic)(MT)?$", re.I)
VN_LEGACY_FONT = re.compile(r"^\.?Vn|^VNI|VnTime|VnArial", re.I)
TCVN3_CH = set("¸µ¶·¹¨©ª«¬®¯¼½¾ÆÇËÎÏÑÖ×ÛÜÞß¡¢£¤¥¦§¿")   # not Ì/À/Á/… (real Vietnamese, CT1 2026-11-23)
VNI_RE = re.compile(r"[A-Za-z][øïûöñäåë]")
STUDENT = re.compile(r"AUTODESK\s+(STUDENT|EDUCATIONAL)", re.I)
DRAFT = re.compile(r"^\s*(DRAFT|BẢN NHÁP|PRELIMINARY|NOT FOR CONSTRUCTION)\s*$", re.I)
LEFTOVER = re.compile(r"\{3D\}|\bCopy of\b|\bUnnamed\b|Chưa đặt tên|\bXXX+\b|^\?+$|#{3,}")   # ### = unfilled ref (CT1)
REVIT_DEFAULTS = {"Owner", "Project Name", "Project Number", "Project Status", "Project Address", "Client Name",
                  "Author", "Designer", "Checker", "Approver", "Issue Date", "Sheet Name", "Sheet Number"}
# Title-block labels used only as a fallback to find a CAD sheet number. STARTER LIST - Cần xác nhận lại
LABELS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "02_title_labels.json")
DEFAULT_LABELS = ["SỐ BẢN VẼ", "SỐ HIỆU BẢN VẼ", "KÝ HIỆU BẢN VẼ", "DRAWING NO", "SHEET NO", "DWG NO"]

ORDER = {"FAIL": 0, "CHECK": 1, "PASS": 2}


# ----------------------------------------------------------------------------------------------------- helpers
def mm(v):
    return round(v / MM, 1)


def paper_name(w, h):
    """ISO name + orientation from page size in mm, or 'custom'."""
    a, b = sorted((w, h))
    for name, (x, y) in ISO.items():
        if abs(a - x) <= SIZE_TOL and abs(b - y) <= SIZE_TOL:
            return name
    return "custom %dx%d" % (round(w), round(h))


def labels(key="sheet_number_labels"):
    default = DEFAULT_LABELS if key == "sheet_number_labels" else ["TÊN BẢN VẼ", "DRAWING TITLE", "SHEET TITLE"]
    try:
        with open(LABELS_FILE, encoding="utf-8") as f:
            return json.load(f).get(key, default)
    except Exception:
        return default


def text_lines(page):
    """Text lines as dicts: text, bbox (pt, page coordinates after rotation), dir, fonts."""
    out = []
    rm = page.rotation_matrix
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            t = "".join(s["text"] for s in ln["spans"]).strip()
            if not t:
                continue
            r = pymupdf.Rect(ln["bbox"])
            if page.rotation:
                r = r * rm
            out.append({"text": re.sub(r"\s+", " ", t), "bbox": tuple(r), "dir": tuple(round(d) for d in ln["dir"]),
                        "fonts": {s["font"] for s in ln["spans"] if s["text"].strip()}})
    return out


def ink_stats(page):
    """Low-res render: ink ratio, colour ratio among ink, ink in the 2-px edge band."""
    pix = page.get_pixmap(dpi=30, colorspace=pymupdf.csRGB, alpha=False)
    a = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3).astype(np.int16)
    mn, mx = a.min(axis=2), a.max(axis=2)
    ink = mn < 235
    n_ink = int(ink.sum())
    colour = int((ink & ((mx - mn) > 40)).sum())
    band = np.zeros(ink.shape, bool)
    band[:2, :] = band[-2:, :] = True
    band[:, :2] = band[:, -2:] = True
    edge = int((ink & band).sum())                      # inked pixels in the outer ~1.7 mm of the paper
    return n_ink / ink.size, (colour / n_ink if n_ink else 0.0), edge


def overlaps(lines, cap=20, thr=0.30):
    """Pairs of horizontal/vertical text lines whose boxes overlap > thr of the smaller box."""
    cell = 40.0
    grid = collections.defaultdict(list)
    for i, ln in enumerate(lines):
        x0, y0, x1, y1 = ln["bbox"]
        for gx in range(int(x0 // cell), int(x1 // cell) + 1):
            for gy in range(int(y0 // cell), int(y1 // cell) + 1):
                grid[(gx, gy)].append(i)
    seen, hits = set(), []
    for ids in grid.values():
        for p in range(len(ids)):
            for q in range(p + 1, len(ids)):
                i, j = ids[p], ids[q]
                if (i, j) in seen:
                    continue
                seen.add((i, j))
                A, B = lines[i], lines[j]
                if len(A["text"]) < 2 or len(B["text"]) < 2 or A["text"] == B["text"]:
                    continue                    # same text twice = plot artefact (CT1 2026-11-23), not a clash
                if A["dir"] not in ((1, 0), (0, 1), (0, -1)) or B["dir"] not in ((1, 0), (0, 1), (0, -1)):
                    continue
                ra, rb = pymupdf.Rect(A["bbox"]), pymupdf.Rect(B["bbox"])
                inter = ra & rb
                if inter.is_empty:
                    continue
                small = min(ra.get_area(), rb.get_area()) or 1
                if inter.get_area() / small > thr:
                    hits.append((A, B))
                    if len(hits) >= cap:
                        return hits
    return hits


LOC_RE = re.compile(r"\s*@@([-\d.]+),([-\d.]+),([-\d.]+),([-\d.]+)@@")


def where(bbox, other=None):
    """Hidden location token (page points). add() takes it out of the text and keeps it as the issue's box, so the
    report can say 'title block' / 'drawing, top-left' and the marked PDF can draw a numbered box there
    (user, 2026-11-23: mm coordinates could not be found in AutoCAD)."""
    r = pymupdf.Rect(bbox)
    if other is not None:
        r |= pymupdf.Rect(other)
    return "@@%.1f,%.1f,%.1f,%.1f@@" % tuple(r)


GRP_RANK = {"Title block": 0, "Content": 1, "Print setup": 2}        # fonts / SHX repeat on every sheet: last


def order_rows(rows):
    """The order of one sheet's problems - the same in the By sheet cell and the marked PDF numbers."""
    return sorted(rows, key=lambda r: (ORDER.get(r["result"], 3), GRP_RANK.get(r["group"], 1)))


def page_map(data):
    """Problems per sheet (file, page) + problems for the whole set. Set rows naming a sheet go to that sheet."""
    by_page = collections.OrderedDict(((p["file"], str(p["page"])), []) for p in data["pages"])
    whole = []
    sheet_pages = collections.defaultdict(list)
    for p in data["pages"]:
        if p.get("sheet"):
            sheet_pages[p["sheet"]].append((p["file"], str(p["page"])))
    for i in sorted(data["issues"], key=lambda i: (ORDER.get(i["result"], 3), i["group"], i["file"], str(i["page"]))):
        if i["file"] == "(set)":
            keys = sheet_pages.get(i["sheet"]) if i["sheet"] else None
            if keys:
                for k in keys:
                    by_page[k].append(i)
            else:
                whole.append(i)
            continue
        pgs = [s.strip() for s in str(i["page"]).split(",") if s.strip()]
        if not pgs:
            whole.append(dict(i, detail="%s: %s" % (i["file"], i["detail"])))
        for s in pgs:
            by_page.setdefault((i["file"], s), []).append(i)
    return by_page, whole


def loc_words(i, p, tb_norm):
    """'title block' or 'drawing, top-left' … from the issue's box."""
    if not i.get("bbox") or not p:
        return ""
    x0, y0, x1, y1 = i["bbox"]
    cx, cy = (x0 + x1) / 2 / (p["w"] * MM), (y0 + y1) / 2 / (p["h"] * MM)
    if tb_norm and tb_norm[0] <= cx <= tb_norm[2] and tb_norm[1] <= cy <= tb_norm[3]:
        return "title block"
    col = "left" if cx < 0.33 else "right" if cx > 0.66 else ""
    row = "top" if cy < 0.33 else "bottom" if cy > 0.66 else ""
    return "drawing, " + ("-".join(x for x in (row, col) if x) or "centre")


# ------------------------------------------------------------------------------------------------ main check
def analyse(pdf_paths, out_dir, list_path, paper, source):
    os.makedirs(os.path.join(out_dir, "pages"), exist_ok=True)
    issues, pages, files = [], [], []
    lbls = [l.upper() for l in labels()]

    def add(f, pno, sheet, group, check, result, detail):
        m = LOC_RE.search(detail)
        bbox = [float(v) for v in m.groups()] if m else None
        issues.append({"file": f, "page": pno, "sheet": sheet, "group": group, "check": check,
                       "result": result, "detail": LOC_RE.sub("", detail), "source": "auto", "bbox": bbox})

    # ---------------- pass 1: per page facts
    for path in pdf_paths:
        fname = os.path.basename(path)
        try:
            doc = pymupdf.open(path)
        except Exception as e:
            add(fname, "", "", "Print setup", "Open file", "FAIL", "cannot open: %s" % e)
            continue
        if doc.needs_pass:
            add(fname, "", "", "Print setup", "Open file", "FAIL", "password protected - cannot check")
            continue
        meta = doc.metadata or {}
        prod = "%s %s" % (meta.get("creator") or "", meta.get("producer") or "")
        src = source if source != "auto" else ("revit" if "revit" in prod.lower() else
                                               "cad" if "autocad" in prod.lower() else "unknown")
        toc = {}
        for lvl, title, pg in doc.get_toc():
            toc.setdefault(pg, title)
        try:
            off_layers = [c["text"] for c in doc.layer_ui_configs() if not c.get("on", True)]
        except Exception:
            off_layers = []
        files.append({"file": fname, "path": path, "pages": doc.page_count, "producer": prod.strip(), "source": src,
                      "off_layers": off_layers})

        font_pages = collections.defaultdict(list)          # (font, embedded) -> pages
        for page in doc:
            pno = page.number + 1
            w, h = page.rect.width / MM, page.rect.height / MM
            lines = text_lines(page)
            ink, colour, edge = ink_stats(page)
            # fonts actually used by text on this page (the font list of the page can hold unused fonts);
            # embedded / type from the page's font resources
            res = {}
            for xref, ext, ftype, base, name, enc in page.get_fonts():
                res[re.sub(r"^[A-Z]{6}\+", "", base or name or "?")] = (ext != "n/a", ftype)
            for font in set().union(*[l["fonts"] for l in lines]) if lines else ():
                emb, ftype = res.get(re.sub(r"^[A-Z]{6}\+", "", font), (True, "?"))
                font_pages[(font, emb, ftype)].append(pno)
            alltext = "\n".join(l["text"] for l in lines)
            cands = []
            for l in lines:
                for m in REVIT_NO.finditer(l["text"]):
                    cx, cy = (l["bbox"][0] + l["bbox"][2]) / 2, (l["bbox"][1] + l["bbox"][3]) / 2
                    cands.append({"no": m.group(0), "x": cx / page.rect.width, "y": cy / page.rect.height,
                                  "bbox": l["bbox"]})
            pages.append({"file": fname, "path": path, "page": pno, "src": src, "w": round(w, 1), "h": round(h, 1),
                          "paper": paper_name(w, h), "orient": "landscape" if w >= h else "portrait",
                          "rotation": page.rotation, "ink": ink, "colour": colour, "edge": edge,
                          "n_text": len(lines), "lines": lines, "alltext": alltext, "cands": cands,
                          "toc": toc.get(pno, ""),
                          # AutoCAD "SHX text as comments" makes one hidden comment per SHX text: count apart
                          "shx": sum(1 for a in page.annots() if (a.info.get("title") or "") == "AutoCAD SHX Text"),
                          "annots": sum(1 for a in page.annots() if (a.info.get("title") or "") != "AutoCAD SHX Text"),
                          "n_pages_file": doc.page_count, "fonts": []})
        # fonts: one issue per font per file
        for (font, emb, ftype), pgs in sorted(font_pages.items()):
            for p in pages:
                if p["file"] == fname and p["page"] in pgs:
                    p["fonts"].append(font)
            pl = ", ".join(map(str, sorted(set(pgs))[:30]))
            if VN_LEGACY_FONT.search(font):
                add(fname, pl, "", "Print setup", "Font", "FAIL", "TCVN3/VNI font '%s' (use Arial Unicode)" % font)
            elif not ARIAL.match(font):
                add(fname, pl, "", "Print setup", "Font", "FAIL", "font '%s' (%s) is not Arial" % (font, ftype))
            if not emb:
                add(fname, pl, "", "Print setup", "Font embedded", "CHECK",
                    "font '%s' is not embedded - may print with a substitute font on another PC" % font)
        if off_layers:
            add(fname, "", "", "Print setup", "PDF layers", "CHECK",
                "PDF layers switched off (hidden on screen, may print): %s" % ", ".join(off_layers[:15]))

    if not pages:
        return finish(out_dir, files, pages, issues, list_path, paper)

    # ---------------- sheet number + name per page (before the title-block region, which is placed around them)
    name_lbls = [l.upper() for l in labels("sheet_name_labels")]
    for p in pages:
        find_sheet(p, lbls, name_lbls)

    # ---------------- title-block region: around the median sheet-number position (same for the whole set)
    best = [p["sn_pos"] for p in pages if p.get("sn_pos")]
    tbx = statistics.median(c[0] for c in best) if best else 0.85
    tby = statistics.median(c[1] for c in best) if best else 0.90
    if tbx > 0.80 and tby > 0.80:
        # number in the bottom-right corner: the title block is the full-height strip on the right (CT1, 2026-11-23)
        strip = [p["tb_left"] for p in pages if p.get("tb_left") is not None]
        left = statistics.median(strip) if strip else tbx - 0.20
        tb_norm = (max(0.0, left - 0.01), 0.0, 1.0, 1.0)
    else:
        tb_norm = (max(0.0, tbx - 0.20), max(0.0, tby - 0.45), 1.0, 1.0)

    def in_tb(p, bbox):
        W, H = p["w"] * MM, p["h"] * MM
        cx, cy = (bbox[0] + bbox[2]) / 2 / W, (bbox[1] + bbox[3]) / 2 / H
        return tb_norm[0] <= cx <= tb_norm[2] and tb_norm[1] <= cy <= tb_norm[3]

    # title-block name fields: label -> how far below it (mm) the value may start (02_title_labels.json)
    try:
        with open(LABELS_FILE, encoding="utf-8") as fh:
            fields = {k.upper(): v for k, v in json.load(fh).get("field_labels", {}).items()}
    except Exception:
        fields = {}
    known_labels = set(fields) | {l.upper() for l in labels() + labels("sheet_name_labels") + labels("other_labels")}

    # ---------------- pass 2: per page checks
    for p in pages:
        f, pno = p["file"], p["page"]
        has_text = p["n_text"] > 0
        sheet = p["sheet"]
        fn_no = REVIT_NO.search(p["file"])
        tc_no = REVIT_NO.search(p["toc"])

        # A. print setup
        if paper and p["paper"] != paper:
            add(f, pno, sheet, "Print setup", "Paper size", "FAIL", "%s %s, expected %s" % (p["paper"], p["orient"], paper))
        elif p["paper"].startswith("custom"):
            add(f, pno, sheet, "Print setup", "Paper size", "CHECK", "non-ISO paper %s mm" % p["paper"][7:])
        if p["ink"] < 0.0002 and not has_text:
            add(f, pno, sheet, "Print setup", "Blank page", "FAIL", "page is empty")
            continue
        if p["edge"] >= 4:
            add(f, pno, sheet, "Print setup", "Paper edge", "CHECK",
                "drawing reaches the outer 2 mm of the paper (%d px at 30 dpi) - may be cut off when printed" % p["edge"])
        if p["colour"] < 0.001:
            add(f, pno, sheet, "Print setup", "Colour", "CHECK", "page is black/grey only - office CTB prints in colour")
        if not has_text:
            add(f, pno, sheet, "Print setup", "Text layer", "CHECK",
                "no selectable text (SHX text, scan or flattened) - title and text checks skipped, visual review only")
        if p["annots"]:
            add(f, pno, sheet, "Print setup", "PDF comments", "CHECK", "%d comment(s)/markup(s) left in the PDF" % p["annots"])
        if p["shx"]:
            add(f, pno, sheet, "Print setup", "SHX text", "FAIL",
                "%d SHX text item(s) (office standard: Arial only, no SHX) - these texts are not checked" % p["shx"])
        if STUDENT.search(p["alltext"]):
            add(f, pno, sheet, "Print setup", "Student stamp", "FAIL", "Autodesk student/educational version stamp")
        tc = [w for w in re.findall(r"\S+", p["alltext"]) if sum(ch in TCVN3_CH for ch in w) >= 1 and re.search(r"[A-Za-z]", w)]
        vn = VNI_RE.findall(p["alltext"])
        if len(tc) >= 3:
            add(f, pno, sheet, "Print setup", "Vietnamese encoding", "FAIL", "TCVN3-looking text: %s" % " ".join(tc[:6]))
        elif len(vn) >= 3:
            add(f, pno, sheet, "Print setup", "Vietnamese encoding", "FAIL", "VNI-looking text: %s" % " ".join(vn[:8]))

        # B. title block
        if not sheet:
            add(f, pno, "", "Title block", "Sheet number", "FAIL" if has_text else "CHECK",
                "no sheet number found" + ("" if has_text else " (no text layer)"))
        if sheet and fn_no and p["n_pages_file"] == 1 and fn_no.group(0) != sheet:
            add(f, pno, sheet, "Title block", "Number vs file name", "FAIL",
                "title block says %s, file name says %s" % (sheet, fn_no.group(0)))
        if sheet and tc_no and tc_no.group(0) != sheet:
            add(f, pno, sheet, "Title block", "Number vs bookmark", "FAIL",
                "title block says %s, bookmark says %s" % (sheet, tc_no.group(0)))

        # bilingual titles (outside the title block)
        tls = [(l, m) for l in p["lines"] if not in_tb(p, l["bbox"]) for m in TL_RE.finditer(l["text"])]
        scs = [(l, m) for l in p["lines"] if not in_tb(p, l["bbox"]) for m in SC_RE.finditer(l["text"])]
        used = set()
        for l, m in tls:
            s = int(m.group(1))
            if s not in SCALES:
                add(f, pno, sheet, "Title block", "Drawing title scale", "FAIL",
                    "'%s' - 1/%d is not an office scale %s" % (l["text"], s, where(l["bbox"])))
            if l["text"] != l["text"].upper():
                add(f, pno, sheet, "Title block", "Drawing title case", "CHECK", "'%s' is not UPPERCASE" % l["text"])
            match = None
            for k, (l2, m2) in enumerate(scs):
                if k in used:
                    continue
                dy = l2["bbox"][1] - l["bbox"][1]
                if l2 is l or (0 < dy < 25 * MM and abs(l2["bbox"][0] - l["bbox"][0]) < 80 * MM):
                    match = k
                    break
            if match is None:
                add(f, pno, sheet, "Title block", "Bilingual title", "CHECK",
                    "'%s' has no English 'SCALE : 1/xx' line below (allowed only for section MTEXT titles) %s"
                    % (l["text"], where(l["bbox"])))
            else:
                used.add(match)
                s2 = int(scs[match][1].group(1))
                if s2 != s:
                    add(f, pno, sheet, "Title block", "Bilingual title", "FAIL",
                        "VN 1/%d but EN 1/%d: '%s' / '%s' %s" % (s, s2, l["text"], scs[match][0]["text"],
                                                                  where(l["bbox"], scs[match][0]["bbox"])))
        for k, (l2, m2) in enumerate(scs):
            if k not in used:
                add(f, pno, sheet, "Title block", "Bilingual title", "FAIL",
                    "'%s' has no Vietnamese 'TL : 1/xx' line above %s" % (l2["text"], where(l2["bbox"])))
        if has_text and not tls and not scs and p["src"] == "revit":
            add(f, pno, sheet, "Title block", "Bilingual title", "CHECK",
                "no 'TL : 1/xx' titles found - Revit view-title format Cần xác nhận lại")

        # title block: any overlap is a fault (A.05.02 CT1: drafter name on top of 'QUẢN LÝ KỸ THUẬT'),
        # the same text written twice, and empty name fields
        tb_lines = [l for l in p["lines"] if in_tb(p, l["bbox"])]
        for A, B in overlaps(tb_lines, thr=0.05):
            add(f, pno, sheet, "Title block", "Title block text overlap", "FAIL",
                "'%s' overlaps '%s' %s" % (A["text"][:40], B["text"][:40], where(A["bbox"], B["bbox"])))
        seen_tb = collections.defaultdict(list)
        for l in tb_lines:
            seen_tb[(l["text"], round(l["bbox"][0] / MM), round(l["bbox"][1] / MM))].append(l)
        for (t, x, y), ls in seen_tb.items():
            if len(ls) > 1 and len(t) >= 3:
                add(f, pno, sheet, "Title block", "Text written twice", "CHECK",
                    "'%s' is written %d times on top of itself %s" % (t, len(ls), where(ls[0]["bbox"])))
        p["field_vals"] = set()
        p["tb_labels"] = sum(1 for l in p["lines"] if l["text"].upper().rstrip(" :") in known_labels)
        for l in tb_lines:
            up = l["text"].upper().rstrip(" :")
            if up not in fields:
                continue
            k = max(p["w"], p["h"]) / 841.0                   # windows are for A1; A0 title blocks are bigger (CT23)
            vals = [o for o in tb_lines if o is not l and 1 * MM < o["bbox"][1] - l["bbox"][1] < fields[up] * k * MM
                    and o["bbox"][0] < l["bbox"][2] + 30 * MM and o["bbox"][2] > l["bbox"][0] - 30 * MM
                    and o["text"].upper().rstrip(" :") not in known_labels]
            if vals:
                p["field_vals"].update(o["text"] for o in vals)
            else:
                add(f, pno, sheet, "Title block", "Empty title-block field", "FAIL", "'%s' is empty %s" % (l["text"], where(l["bbox"])))

        # C. content (title-block text is checked above)
        for A, B in overlaps([l for l in p["lines"] if not in_tb(p, l["bbox"])]):
            add(f, pno, sheet, "Content", "Overlapping text", "CHECK", "'%s' overlaps '%s' %s" % (A["text"][:40], B["text"][:40], where(A["bbox"], B["bbox"])))
        for l in p["lines"]:
            if LEFTOVER.search(l["text"]):
                add(f, pno, sheet, "Content", "Leftover text", "FAIL", "'%s' %s" % (l["text"][:60], where(l["bbox"])))
            elif l["text"] in REVIT_DEFAULTS:
                add(f, pno, sheet, "Content", "Placeholder text", "CHECK", "Revit default value '%s' %s" % (l["text"], where(l["bbox"])))
            elif DRAFT.match(l["text"]):
                add(f, pno, sheet, "Content", "Draft stamp", "CHECK", "'%s' %s" % (l["text"], where(l["bbox"])))

    # ---------------- set-level checks
    by_no = collections.defaultdict(list)
    for p in pages:
        if p.get("sheet"):
            by_no[p["sheet"]].append("%s p%d" % (p["file"], p["page"]))
    for no, where_ in by_no.items():
        if len(where_) > 1:
            add("(set)", "", no, "Title block", "Duplicate sheet number", "FAIL", "%s used on %s" % (no, "; ".join(where_)))
    # gaps: any '<prefix><sep><digits>' number (ACD.07.01, A.06.05 …); group = everything before the last digits
    groups = collections.defaultdict(list)
    for no in by_no:
        m = re.fullmatch(r"(.*\D)(\d{2,3})", no)
        if m and re.search(r"\d", m.group(1)):
            groups[m.group(1)].append((int(m.group(2)), len(m.group(2))))
    for g, nums in groups.items():
        width = collections.Counter(w for n, w in nums).most_common(1)[0][0]
        nums = sorted({n for n, w in nums})
        miss = [n for n in range(nums[0], nums[-1] + 1) if n not in nums]
        if miss:
            add("(set)", "", g.rstrip("."), "Title block", "Sheet number gap", "CHECK",
                "missing in %s: %s (check if intentional)" % (g.rstrip("."), ", ".join("%s%0*d" % (g, width, n) for n in miss[:20])))
    # page order inside each file follows the sheet numbers (CT23 08.pdf: A.08.19 before A.08.18)
    def sort_key(no):
        return [int(x) if x.isdigit() else x for x in re.findall(r"\d+|[A-Za-z]+", no)]
    for fname in dict.fromkeys(p["file"] for p in pages):
        seq = [p for p in pages if p["file"] == fname and p.get("sheet")]
        for a, b in zip(seq, seq[1:]):
            if re.sub(r"\w", "", a["sheet"]) != re.sub(r"\w", "", b["sheet"]):
                continue                                       # A.0802 vs A.08.03: reported as a format problem
            try:
                wrong = sort_key(b["sheet"]) < sort_key(a["sheet"])
            except TypeError:                                  # number vs letter part: not comparable
                wrong = False
            if wrong:
                add(fname, b["page"], b["sheet"], "Title block", "Sheet order", "CHECK",
                    "%s comes after %s (page %d) - pages out of order in the PDF" % (b["sheet"], a["sheet"], a["page"]))
    sizes = collections.Counter(p["paper"] for p in pages if p["ink"] >= 0.0002 or p["n_text"])
    if len(sizes) > 1 and not paper:
        main = sizes.most_common(1)[0][0]
        for p in pages:
            if p["paper"] != main and (p["ink"] >= 0.0002 or p["n_text"]):
                add(p["file"], p["page"], p.get("sheet", ""), "Print setup", "Mixed paper sizes", "CHECK",
                    "%s while most sheets are %s" % (p["paper"], main))

    # signatures: a sign-off field with (almost) no ink while the same field is signed on other sheets of the set
    try:
        with open(LABELS_FILE, encoding="utf-8") as fh:
            sig_fields = {k.upper(): v for k, v in json.load(fh).get("signature_fields", {}).items()}
    except Exception:
        sig_fields = {}
    if sig_fields:
        scores = collections.defaultdict(list)                # label -> [(p, score, band)]
        docs = {}
        for p in pages:
            if not p["n_text"]:
                continue
            labs = [l for l in p["lines"] if l["text"].upper().rstrip(" :") in sig_fields and in_tb(p, l["bbox"])]
            if not labs:
                continue
            d = docs.get(p["path"]) or docs.setdefault(p["path"], pymupdf.open(p["path"]))
            page = d[p["page"] - 1]
            k = max(p["w"], p["h"]) / 841.0
            for l in labs:
                up = l["text"].upper().rstrip(" :")
                band = pymupdf.Rect(l["bbox"][0] - 2 * MM, l["bbox"][1] - 1 * MM, page.rect.width - 1 * MM,
                                    l["bbox"][1] + sig_fields[up] * k * MM)
                scores[up].append((p, signature_ink(page, band, p["lines"]) / (k * k), band, l["text"]))
        for d in docs.values():
            d.close()
        for up, rows in scores.items():
            signed = [r for r in rows if r[1] >= 40]
            if len(signed) < max(2, 0.3 * len(rows)):           # this field is not signed in this set: no check
                continue
            for p, sc, band, txt in rows:
                if sc < 15:
                    add(p["file"], p["page"], p.get("sheet", ""), "Title block", "Signature missing", "FAIL",
                        "no signature in '%s' (signed on %d of %d sheets) %s" % (txt, len(signed), len(rows), where(tuple(band))))

    # title block missing: most sheets show the title-block labels, this one (with text) shows almost none
    # (CT23 A.08.30: plotted without the title block, only a loose name / number left)
    with_lbl = [p for p in pages if p.get("tb_labels", 0) >= 5]
    if len(with_lbl) >= 0.6 * len([p for p in pages if p["n_text"]]):
        for p in pages:
            if p["n_text"] and p.get("tb_labels", 0) < 2:
                add(p["file"], p["page"], p.get("sheet", ""), "Title block", "Title block missing", "FAIL",
                    "no title-block labels on this sheet (%d found; most sheets have %d+) - printed without the title block?"
                    % (p.get("tb_labels", 0), min(q["tb_labels"] for q in with_lbl)))

    # title-block text that differs from the rest of the set (pages with text, same paper size)
    for size in sizes:
        grp = [p for p in pages if p["paper"] == size and p["n_text"] and not p.get("is_list")]
        if len(grp) < 3:
            continue
        cnt = collections.Counter()
        tbl = {}
        for p in grp:
            t = set(l["text"] for l in p["lines"] if in_tb(p, l["bbox"]) and len(l["text"]) >= 4
                    and not REVIT_NO.search(l["text"]))
            tbl[id(p)] = t
            cnt.update(t)
        const = [t for t, n in cnt.items() if n >= 0.6 * len(grp)]
        # names in fields (drafter, …) change from sheet to sheet: an empty field is reported above, not here
        names = set().union(*[p.get("field_vals", set()) for p in grp])
        # title-block text that sits elsewhere than on most sheets (a field moved onto the next one)
        pos = collections.defaultdict(list)
        for p in grp:
            for l in p["lines"]:
                if in_tb(p, l["bbox"]) and len(l["text"]) >= 4:
                    pos[l["text"]].append((p, l["bbox"][0] / MM, l["bbox"][1] / MM, l["bbox"]))
        for t, occ in pos.items():
            if len({id(o[0]) for o in occ}) < 3:
                continue
            # usual places = positions used on >= 30 % of the sheets that carry this text (a name can sit in two
            # fields on every sheet, e.g. BÙI NGỌC LÂM under TỔNG GIÁM ĐỐC and CHỦ NHIỆM DỰ ÁN, CT5)
            n_pages = len({id(o[0]) for o in occ})
            cx = collections.Counter(round(o[1]) for o in occ)
            cy = collections.Counter(round(o[2]) for o in occ)
            xs = [v for v, n in cx.items() if n >= 0.3 * n_pages]
            ys = [v for v, n in cy.items() if n >= 0.3 * n_pages]
            if not ys:
                continue
            for p, x, y, bb in occ:
                near_x = any(abs(x - v) <= 3 for v in xs)
                d = min(abs(y - v) for v in ys)
                my = min(ys, key=lambda v: abs(y - v))
                # > 2.5 mm: whole title blocks sit up to 1.5 mm apart (CT1); sheet-name lines wrap differently
                if d > 2.5 and near_x and t not in p.get("name", ""):
                    add(p["file"], p["page"], p.get("sheet", ""), "Title block", "Title block text moved", "CHECK",
                        "'%s' is %.1f mm %s than on most sheets %s"
                        % (t, abs(y - my), "lower" if y > my else "higher", where(bb)))
        for p in grp:
            have = tbl[id(p)]
            for c in const:
                if c in have:
                    continue
                near = difflib.get_close_matches(c, list(have), n=1, cutoff=0.80)
                if near:
                    bb = next((l["bbox"] for l in p["lines"] if l["text"] == near[0] and in_tb(p, l["bbox"])), None)
                    add(p["file"], p["page"], p.get("sheet", ""), "Title block", "Title block consistency", "FAIL",
                        "'%s' here, but '%s' on most sheets %s" % (near[0], c, where(bb) if bb else ""))
                elif c not in names:
                    add(p["file"], p["page"], p.get("sheet", ""), "Title block", "Title block consistency", "CHECK",
                        "'%s' (on most sheets) not found in this title block" % c)

    # drawing list: from -list, or a page with >= 5 sheet numbers
    listed = read_list(list_path) if list_path else []
    list_src = os.path.basename(list_path) if list_path else ""
    if not listed:
        for p in pages:
            nos = []
            for c in p["cands"]:
                if c["no"] != p.get("sheet") and c["no"] not in nos:
                    nos.append(c["no"])
            if len(nos) >= 5:
                listed, list_src = nos + ([p["sheet"]] if p.get("sheet") else []), "%s p%d" % (p["file"], p["page"])
                p["is_list"] = True
                break
    if listed:
        found = set(by_no)
        for no in listed:
            if no not in found:
                add("(set)", "", no, "Title block", "Drawing list", "FAIL", "%s is in the drawing list (%s) but not in the set" % (no, list_src))
        for no in sorted(found):
            if no not in listed:
                add("(set)", "", no, "Title block", "Drawing list", "FAIL", "%s is in the set but not in the drawing list (%s)" % (no, list_src))

    # sheet-number format: same shape as most of the set (A.08.01 vs A.0801)
    shape = lambda s: re.sub(r"[A-Za-z]", "A", re.sub(r"\d", "9", s))
    shapes = collections.Counter(shape(n) for n in by_no)
    if len(by_no) >= 3:
        main = shapes.most_common(1)[0][0]
        for no in sorted(by_no):
            # only a different separator pattern counts (cover sheets like A.07.0A are fine)
            if re.sub(r"\w", "", no) != re.sub(r"\w", "", main):
                add("(set)", "", no, "Title block", "Sheet number format", "CHECK",
                    "%s is written differently from most sheets (%s) - on %s" % (no, main.replace("9", "N"), "; ".join(by_no[no])))

    # a set drawn with VN-only titles throughout: one set row instead of one per page (CT1, 2026-11-23)
    no_en = [i for i in issues if i["check"] == "Bilingual title" and "no English" in i["detail"]]
    if len(no_en) >= 10:
        pg = collections.OrderedDict()
        for i in no_en:
            pg.setdefault(i["file"], []).append(str(i["page"]))
        issues[:] = [i for i in issues if i not in no_en]
        add("(set)", "", "", "Title block", "Bilingual title", "CHECK",
            "%d drawing titles have only the VN 'TL' line, no English 'SCALE : 1/xx' line (office format is two lines). "
            "Pages: %s" % (len(no_en), "; ".join("%s p%s" % (f, ",".join(sorted(set(v), key=int))) for f, v in pg.items())))

    issues[:] = compact(issues)
    render(pages, out_dir, tb_norm)
    return finish(out_dir, files, pages, issues, list_path, paper, tb_norm)


def find_sheet(p, lbls, name_lbls):
    """Sheet number (+ where on the page) and sheet name for one page. Sets p[sheet, sheet_how, sn_pos, name, tb_left]."""
    W, H = p["w"] * MM, p["h"] * MM
    sheet, how, pos = "", "", None
    if p["cands"]:                                       # Revit-style number, bottom-right-most
        c = max(p["cands"], key=lambda c: c["x"] + c["y"])
        sheet, how, pos = c["no"], "title block", (c["x"], c["y"])
    else:                                                # CAD: the text next to / below a label
        for l in p["lines"]:
            if any(lb in l["text"].upper() for lb in lbls):
                near = [o for o in p["lines"] if o is not l and 0 <= o["bbox"][1] - l["bbox"][1] < 25 * MM
                        and abs(o["bbox"][0] - l["bbox"][0]) < 60 * MM and re.search(r"\d", o["text"])
                        and not any(lb in o["text"].upper() for lb in lbls) and len(o["text"]) <= 20]
                if near:
                    o = min(near, key=lambda o: abs(o["bbox"][1] - l["bbox"][1]) + abs(o["bbox"][0] - l["bbox"][0]))
                    sheet, how = o["text"], "label '%s'" % l["text"]
                    pos = ((o["bbox"][0] + o["bbox"][2]) / 2 / W, (o["bbox"][1] + o["bbox"][3]) / 2 / H)
                    break
    fn_no = REVIT_NO.search(p["file"])
    tc_no = REVIT_NO.search(p["toc"])
    if not sheet and fn_no and p["n_pages_file"] == 1:
        sheet, how = fn_no.group(0), "file name"
    if not sheet and tc_no:
        sheet, how = tc_no.group(0), "bookmark"
    # sheet name: file name / bookmark "<number> - <name>", else the lines under a name label
    name, tb_left = "", None
    for s in (p["toc"], os.path.splitext(p["file"])[0] if p["n_pages_file"] == 1 else ""):
        m = REVIT_NO.search(s or "")
        if m and s[m.end():].strip(" -_"):
            name = s[m.end():].strip(" -_")
            break
    for l in p["lines"]:
        if any(lb in l["text"].upper() for lb in name_lbls):
            tb_left = l["bbox"][0] / W
            if not name:
                below = sorted([o for o in p["lines"] if 0 < o["bbox"][1] - l["bbox"][1] < 40 * MM
                                and o["bbox"][0] >= l["bbox"][0] - 5 * MM
                                and not any(lb in o["text"].upper() for lb in lbls + name_lbls)
                                and o["text"] != sheet], key=lambda o: o["bbox"][1])
                parts = []
                for o in below:                       # stop at the next field label (a short UPPERCASE line + gap)
                    if parts and o["bbox"][1] - prev > 12 * MM:
                        break
                    parts.append(o["text"])
                    prev = o["bbox"][1]
                name = " ".join(parts)
            break
    p.update(sheet=sheet, sheet_how=how, sn_pos=pos, name=name, tb_left=tb_left)


def signature_ink(page, band, lines, dpi=100):
    """Ink pixels in a title-block sign-off field, with its texts and box lines taken out. A signature is drawn as
    lines or a picture, never text, so this is how a missing one shows (CT1 A.07.17, user 2026-11-23).
    Unsigned fields score 0-5 at 100 dpi on A1, signed ones 150-600. Ink is anything darker than 245 / 255, because
    some signatures are plotted very light grey (VŨ THỊ HẰNG, A.16.0x: 2 at < 200, 344 at < 245)."""
    pix = page.get_pixmap(dpi=dpi, clip=band, alpha=False, colorspace=pymupdf.csRGB)
    a = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
    ink = a.min(axis=2) < 245
    s = dpi / 72
    for l in lines:
        r = pymupdf.Rect(l["bbox"])
        if r.intersects(band):
            x0, x1 = int((r.x0 - band.x0) * s) - 2, int((r.x1 - band.x0) * s) + 2
            y0, y1 = int((r.y0 - band.y0) * s) - 2, int((r.y1 - band.y0) * s) + 2
            ink[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] = False
    rows, cols = ink.mean(axis=1) > 0.5, ink.mean(axis=0) > 0.5       # the field's box lines
    for d in (-1, 0, 1):
        ink[np.roll(rows, d), :] = False
        ink[:, np.roll(cols, d)] = False
    return int(ink.sum())


def compact(issues, keep=3):
    """More than `keep` rows of one check on one page -> one row with the count and the first items."""
    groups = collections.OrderedDict()
    for i in issues:
        groups.setdefault((i["file"], str(i["page"]), i["check"], i["result"]), []).append(i)
    out = []
    for rows in groups.values():
        if len(rows) <= keep or rows[0]["file"] == "(set)":
            out += rows
            continue
        r = dict(rows[0])
        r["detail"] = "%d items, e.g. %s" % (len(rows), " · ".join(x["detail"] for x in rows[:keep]))
        r["bboxes"] = [x["bbox"] for x in rows if x.get("bbox")]          # every item gets a box in the marked PDF
        out.append(r)
    return out


def read_list(path):
    vals = []
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        for ws in wb.worksheets:
            for row in ws.iter_rows(values_only=True):
                vals.append([("" if v is None else str(v)).strip() for v in row])
    elif ext == ".pdf":
        with pymupdf.open(path) as d:
            for pg in d:
                vals += [[ln] for ln in pg.get_text().splitlines()]
    else:
        import csv
        with open(path, encoding="utf-8-sig") as f:
            vals = [[c.strip() for c in r] for r in csv.reader(f)]
    rev = []
    for r in vals:
        for c in r:
            for m in REVIT_NO.finditer(c):
                if m.group(0) not in rev:
                    rev.append(m.group(0))
    if rev:
        return rev
    return [r[0] for r in vals[1:] if r and r[0]]          # first column, header skipped


def render(pages, out_dir, tb_norm):
    """Full page (longest side 2400 px) + title-block crop (200 dpi) for the agent's visual review."""
    open_docs = {}
    for k, p in enumerate(pages, 1):
        d = open_docs.get(p["path"]) or open_docs.setdefault(p["path"], pymupdf.open(p["path"]))
        page = d[p["page"] - 1]
        base = "%s_p%03d" % (re.sub(r"[^\w.-]+", "_", os.path.splitext(p["file"])[0])[:40], p["page"])
        zoom = 2400 / max(page.rect.width, page.rect.height)
        page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).save(os.path.join(out_dir, "pages", base + ".png"))
        R = page.rect
        clip = pymupdf.Rect(R.x0 + tb_norm[0] * R.width, R.y0 + tb_norm[1] * R.height, R.x1, R.y1)
        z2 = min(200 / 72, 2400 / max(clip.width, clip.height))
        page.get_pixmap(matrix=pymupdf.Matrix(z2, z2), clip=clip, alpha=False).save(os.path.join(out_dir, "pages", base + "_tb.png"))
        p["png"], p["png_tb"] = base + ".png", base + "_tb.png"
    for d in open_docs.values():
        d.close()


# ----------------------------------------------------------------------------------------------------- output
def finish(out_dir, files, pages, issues, list_path, paper, tb_norm=None):
    slim = [{k: v for k, v in p.items() if k not in ("lines", "alltext", "cands", "field_vals", "tb_labels")} for p in pages]
    data = {"created": datetime.datetime.now().isoformat(timespec="seconds"), "files": files, "pages": slim,
            "issues": issues, "list": list_path, "paper": paper, "tb_norm": tb_norm}
    with open(os.path.join(out_dir, "qc.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    write_xlsx(out_dir, data)
    write_marked(out_dir, data)
    return data


CHECKS =[("Print setup", c) for c in ("Open file", "Paper size", "Mixed paper sizes", "Blank page", "Paper edge", "Font",
                                        "Font embedded", "Vietnamese encoding", "Colour", "Text layer", "PDF comments",
                                        "PDF layers", "Student stamp")] + \
         [("Title block", c) for c in ("Sheet number", "Duplicate sheet number", "Sheet number gap", "Number vs file name",
                                        "Number vs bookmark", "Title block consistency", "Drawing title scale",
                                        "Drawing title case", "Bilingual title", "Drawing list")] + \
         [("Content", c) for c in ("Overlapping text", "Leftover text", "Placeholder text", "Draft stamp")]


def write_xlsx(out_dir, data):
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    fills = {"FAIL": PatternFill("solid", fgColor="F8CBAD"), "CHECK": PatternFill("solid", fgColor="FFE699"),
             "PASS": PatternFill("solid", fgColor="C6E0B4")}
    bold = Font(bold=True)
    issues = sorted(data["issues"], key=lambda i: (ORDER.get(i["result"], 3), i["group"], i["file"], str(i["page"])))
    wb = openpyxl.Workbook()

    # Summary
    ws = wb.active
    ws.title = "Summary"
    ws.append(["PDF QC report", data["created"]])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([])
    ws.append(["File", "Pages", "Made by", "Source"])
    for c in ws[3]:
        c.font = bold
    for f in data["files"]:
        ws.append([f["file"], f["pages"], f["producer"], f["source"]])
    ws.append([])
    tot = collections.Counter(i["result"] for i in issues)
    ws.append(["Total", "FAIL %d" % tot["FAIL"], "CHECK %d" % tot["CHECK"], "pages %d" % len(data["pages"])])
    ws.append([])
    ws.append(["Group", "Check", "Result", "FAIL", "CHECK", "Source"])
    hdr = ws.max_row
    for c in ws[hdr]:
        c.font = bold
    seen = set()
    for g, c in CHECKS + sorted({(i["group"], i["check"]) for i in issues if i["source"] == "visual"}):
        if (g, c) in seen:
            continue
        seen.add((g, c))
        sub = [i for i in issues if i["group"] == g and i["check"] == c]
        n = collections.Counter(i["result"] for i in sub)
        res = "FAIL" if n["FAIL"] else "CHECK" if n["CHECK"] else "PASS"
        ws.append([g, c, res, n["FAIL"], n["CHECK"], "visual" if any(i["source"] == "visual" for i in sub) else "auto"])
        ws.cell(ws.max_row, 3).fill = fills[res]
    for col, wdt in zip("ABCDEF", (34, 28, 40, 12, 12, 10)):
        ws.column_dimensions[col].width = wdt

    # By sheet: one row per sheet, all its problems in one cell (user's request, CT1 2026-11-23)
    ws = wb.create_sheet("By sheet")
    by_page, whole = page_map(data)
    names = {(p["file"], str(p["page"])): p for p in data["pages"]}

    def cell(rows, p=None):
        out = []
        for n, r in enumerate(order_rows(rows), 1):
            w = loc_words(r, p, data.get("tb_norm")) if r["file"] != "(set)" else ""
            out.append("%d. %s - %s: %s%s%s" % (n, r["result"], r["check"], r["detail"].strip(),
                                               " [%s]" % w if w else "", " (visual)" if r["source"] == "visual" else ""))
        return "\n".join(out)

    ws.append(["No", "File", "Page", "Sheet no.", "Sheet name", "FAIL", "CHECK",
               "Problems (FAIL first) - the numbers match the red boxes in marked\\<file>_QC.pdf", "Status", "Note"])
    for c in ws[1]:
        c.font = bold
    out_rows = []
    if whole:
        out_rows.append(("(whole set)", "", "", "Applies to the whole set / several sheets", whole))
    for (f, pg), rows in by_page.items():
        p = names.get((f, pg), {})
        out_rows.append((f, int(pg) if pg.isdigit() else pg, p.get("sheet", ""), p.get("name", ""), rows))
    for n, (f, pg, no, nm, rows) in enumerate(out_rows, 1):
        k = collections.Counter(r["result"] for r in rows)
        ws.append([n, f, pg, no, nm, k["FAIL"], k["CHECK"], cell(rows, names.get((f, str(pg)))) or "no problem found", "", ""])
        r = ws.max_row
        ws.cell(r, 8).alignment = Alignment(wrap_text=True, vertical="top")
        for col in (1, 2, 3, 4, 5, 6, 7, 9, 10):
            ws.cell(r, col).alignment = Alignment(wrap_text=True, vertical="top")
        res = "FAIL" if k["FAIL"] else "CHECK" if k["CHECK"] else "PASS"
        ws.cell(r, 4).fill = fills[res]
        lines = sum(1 + len(x["detail"]) // 120 for x in rows) or 1
        ws.row_dimensions[r].height = min(409, 15 * lines)
    for col, wdt in zip("ABCDEFGHIJ", (5, 12, 6, 12, 34, 6, 7, 120, 14, 30)):
        ws.column_dimensions[col].width = wdt
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    # Issues (one row per problem)
    ws = wb.create_sheet("Issues")
    ws.append(["No", "File", "Page", "Sheet no.", "Group", "Check", "Result", "Detail", "Source"])
    for c in ws[1]:
        c.font = bold
    for n, i in enumerate(issues, 1):
        ws.append([n, i["file"], str(i["page"]), i["sheet"], i["group"], i["check"], i["result"], i["detail"], i["source"]])
        ws.cell(ws.max_row, 7).fill = fills.get(i["result"], fills["CHECK"])
        ws.cell(ws.max_row, 8).alignment = Alignment(wrap_text=True, vertical="top")
    for col, wdt in zip("ABCDEFGHI", (6, 30, 10, 14, 13, 24, 9, 90, 8)):
        ws.column_dimensions[col].width = wdt
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    # Sheets
    ws = wb.create_sheet("Sheets")
    ws.append(["File", "Page", "Sheet no.", "Found by", "Sheet name (file/bookmark)", "Paper", "Orientation",
               "W mm", "H mm", "Text lines", "Fonts", "FAIL", "CHECK", "Picture"])
    for c in ws[1]:
        c.font = bold
    for p in data["pages"]:
        mine = [i for i in issues if i["file"] == p["file"] and str(i["page"]) == str(p["page"])]
        n = collections.Counter(i["result"] for i in mine)
        ws.append([p["file"], p["page"], p.get("sheet", ""), p.get("sheet_how", ""), p.get("name", ""), p["paper"],
                   p["orient"], p["w"], p["h"], p["n_text"], ", ".join(sorted(set(p["fonts"]))), n["FAIL"], n["CHECK"],
                   p.get("png", "")])
    for col, wdt in zip("ABCDEFGHIJKLMN", (30, 6, 14, 18, 40, 10, 11, 8, 8, 9, 40, 6, 7, 30)):
        ws.column_dimensions[col].width = wdt
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    wb.save(os.path.join(out_dir, "qc_report.xlsx"))


def write_marked(out_dir, data):
    """A marked-up COPY of each PDF in <out_dir>\\marked\\<name>_QC.pdf: a red box + number at every problem that has a
    place, and one note per sheet (top-left) listing all its problems with the same numbers as the By sheet cell.
    The source PDFs are only read; the copy is saved under a new name (user, 2026-11-23)."""
    os.makedirs(os.path.join(out_dir, "marked"), exist_ok=True)
    by_page, _ = page_map(data)
    pinfo = {(p["file"], str(p["page"])): p for p in data["pages"]}
    red = (0.9, 0, 0)
    for f in data["files"]:
        if not os.path.exists(f.get("path", "")):
            continue
        doc = pymupdf.open(f["path"])
        for page in doc:
            rows = order_rows(by_page.get((f["file"], str(page.number + 1)), []))
            if not rows:
                continue
            p = pinfo.get((f["file"], str(page.number + 1)))
            derot = page.derotation_matrix
            pad = 3 * MM
            lines, placed = [], []
            for n, r in enumerate(rows, 1):
                w = loc_words(r, p, data.get("tb_norm")) if r["file"] != "(set)" else ""
                txt = "%d. %s - %s: %s%s" % (n, r["result"], r["check"], r["detail"].strip(), " [%s]" % w if w else "")
                lines.append(txt)
                boxes = r.get("bboxes") or ([r["bbox"]] if r.get("bbox") else [])
                if r["file"] == "(set)":
                    boxes = []
                for b in boxes[:40]:
                    rr = pymupdf.Rect(b)
                    rr = pymupdf.Rect(rr.x0 - pad, rr.y0 - pad, rr.x1 + pad, rr.y1 + pad)
                    a = page.add_rect_annot(rr * derot)
                    a.set_colors(stroke=red)
                    a.set_border(width=1.5)
                    a.set_info(title="PDF QC", content=txt)
                    a.update()
                    lab = pymupdf.Rect(rr.x0 - 2 * MM, rr.y0 - 9 * MM, rr.x0 + 10 * MM, rr.y0 - 1 * MM)
                    while any(lab.intersects(q) for q in placed):     # two boxes at one spot: labels side by side
                        lab = lab + (12 * MM, 0, 12 * MM, 0)
                    placed.append(lab)
                    t = page.add_freetext_annot(lab * derot, str(n), fontsize=14, text_color=red,
                                                rotate=page.rotation, fill_color=(1, 1, 1))
                    t.set_info(title="PDF QC")                 # (content = the shown text for a FreeText box)
                    t.update(text_color=red, fill_color=(1, 1, 1), rotate=page.rotation)
            note = page.add_text_annot(pymupdf.Point(15 * MM, 15 * MM) * derot, "\n".join(lines), icon="Note")
            note.set_info(title="PDF QC - %d problem(s)" % len(rows), content="\n".join(lines))
            note.set_colors(stroke=red)
            note.update()
        base = os.path.splitext(f["file"])[0]
        doc.save(os.path.join(out_dir, "marked", base + "_QC.pdf"), garbage=1, deflate=True)
        doc.close()


def merge(out_dir, visual_path):
    with open(os.path.join(out_dir, "qc.json"), encoding="utf-8") as f:
        data = json.load(f)
    with open(visual_path, encoding="utf-8-sig") as f:      # -sig: PowerShell writes a BOM
        vis = json.load(f)
    data["issues"] = [i for i in data["issues"] if i["source"] != "visual"]       # re-merge replaces old visual rows
    for v in vis:
        rm = v.get("rect_mm")                         # optional [x0, y0, x1, y1] mm from the page's top-left
        data["issues"].append({"file": v.get("file", ""), "page": v.get("page", ""), "sheet": v.get("sheet", ""),
                               "group": v.get("group", "Content"), "check": v.get("check", "Visual review"),
                               "result": v.get("result", "CHECK"), "detail": v.get("detail", ""), "source": "visual",
                               "bbox": [c * MM for c in rm] if rm else None})
    with open(os.path.join(out_dir, "qc.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    write_xlsx(out_dir, data)
    write_marked(out_dir, data)
    return data


def zoom(pdf, pno, rect, out, dpi):
    x0, y0, x1, y1 = [float(v) * MM for v in rect.split(",")]
    with pymupdf.open(pdf) as d:
        page = d[pno - 1]
        clip = pymupdf.Rect(x0, y0, x1, y1) + (page.rect.x0, page.rect.y0, page.rect.x0, page.rect.y0)
        page.get_pixmap(dpi=dpi, clip=clip, alpha=False).save(out)
    print("saved", out)


# ------------------------------------------------------------------------------------------------------ CLI
if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-pdf", "--pdf")
    ap.add_argument("-outDir", "--outDir")
    ap.add_argument("-list", "--list")
    ap.add_argument("-paper", "--paper", choices=list(ISO))
    ap.add_argument("-source", "--source", default="auto", choices=["auto", "cad", "revit"])
    ap.add_argument("-merge", "--merge")
    ap.add_argument("-zoom", "--zoom")
    ap.add_argument("-page", "--page", type=int, default=1)
    ap.add_argument("-rect", "--rect")
    ap.add_argument("-out", "--out")
    ap.add_argument("-dpi", "--dpi", type=int, default=200)
    a = ap.parse_args()
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")

    if a.zoom:
        zoom(a.zoom, a.page, a.rect, a.out, a.dpi)
        sys.exit(0)
    if not a.outDir:
        ap.error("-outDir is required")
    if a.merge:
        d = merge(a.outDir, a.merge)
    else:
        if not a.pdf:
            ap.error("-pdf is required")
        if os.path.isdir(a.pdf):
            paths = sorted(os.path.join(a.pdf, n) for n in os.listdir(a.pdf) if n.lower().endswith(".pdf"))
        else:
            paths = [a.pdf]
        if not paths:
            ap.error("no PDF found in %s" % a.pdf)
        d = analyse(paths, a.outDir, a.list, a.paper, a.source)
    n = collections.Counter(i["result"] for i in d["issues"])
    print("PDF QC: %d file(s), %d page(s) - FAIL %d, CHECK %d" % (len(d["files"]), len(d["pages"]), n["FAIL"], n["CHECK"]))
    print("Report:", os.path.join(a.outDir, "qc_report.xlsx"))
