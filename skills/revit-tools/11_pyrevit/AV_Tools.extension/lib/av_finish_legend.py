# -*- coding: utf-8 -*-
"""
Finish legend - the material legend of a lát sàn sheet (shared logic)
=====================================================================
Version 0.1 (2026-11-05). Used by Auto annotate (lib/av_auto_annotate.py, tags kind "legend"):
the agent (CPython 3) and the pyRevit button (IronPython 2.7), so Python 2/3 compatible.

User 2026-11-05: "a simple keynote legend that'll contain all the info", drawn like the legend under the keyplan
of the user's sample sheet (Archivina A-07.01 CHI TIẾT LÕI THANG LT01): sections, each row = sample + code |
description, only the codes used on the sheet. First sections: HOÀN THIỆN CHÂN TƯỜNG (skirting) and HOÀN THIỆN
SÀN (floor finishes). Styles and sizes copied from P5's own legend 'GHI CHU LAT SAN PHÒNG KỸ THUẬT'.
v0.3 (user: "add one for ceiling and wall", "Tagged only"): + HOÀN THIỆN TƯỜNG XÂY and HOÀN THIỆN TRẦN sections from
the tags of the sheet's TƯỜNG XÂY / TRẦN plans.

What it reads (nothing on drive A:; the P5 keynote file is there, so descriptions come from P5's legends):
  - codes: floor finish tags (keynote / floor tags on floors) and skirting notes (text notes whose leader ends
    on a detail line) in the sheet's lát sàn views;
  - descriptions + fill samples: the rows of the legends already in the model (code text, fill region and
    description text on one row); a code found nowhere -> '[Chờ bổ sung]'.

MODIFIES THE MODEL: one new legend view (a duplicate of an existing legend, emptied), text / lines / fills in
it, and one viewport on the sheet under the keyplan. Nothing existing is edited.
"""
import re

try:
    from pyrevit.api import DB
except ImportError:
    from pyrevit import DB

FT = 304.8
VERSION = "0.11"  # 0.11 (2026-11-16): skirting notes still reading '[Chờ bổ sung]' get a CHÂN TƯỜNG row (line
                  #     sample, code and description '[Chờ bổ sung]') instead of being left out
                  # 0.10 (2026-11-07, speed): annotations read from the plans' own elements (no visibility
                  #     pass), each read once per build; one device search per plan/link; one pass over the
                  #     legends' texts; no regenerate for one-line texts; one sheet regenerate to place
                  # 0.9 (2026-11-06): the user's ACD.04.11 corrections: big device symbols kept and centred,
                  #     divider through the device rows, floor diamond 9 x 9 mm; device names from this tool's
                  #     own legends first, matched by the symbol's centre
                  # 0.8 (2026-11-06): named 'GHI CHÚ - <sheet>'; + GHI CHÚ THIẾT BỊ TRẦN (devices shown) and
                  #     BẢNG KÝ HIỆU (the sheet's tag families with arrows to their meaning)
                  # 0.7 (2026-11-06): + tagged wall finishes again (section GHI CHÚ HOÀN THIỆN TƯỜNG XÂY)
                  # 0.6 (2026-11-05): overall legend of many sheets (legend_overall, not placed); skirting notes
                  #     still reading '[Chờ bổ sung]' are left out and reported
                  # 0.2 (2026-11-05): fill = the fill region type named like the code, before a legend row's
                  # 0.3 (2026-11-05): + wall finish and ceiling sections (tagged codes of the sheet's TƯỜNG XÂY /
                  #     TRẦN views), legend named 'GHI CHÚ VLHT - <sheet>'
                  # 0.4 (2026-11-05): walls = every wall shown in the TƯỜNG XÂY plans, one row per hatch
                  #     (section GHI CHÚ TƯỜNG XÂY) instead of the tagged wall finishes
                  # 0.5 (2026-11-05): ceiling fill = the hatch the tagged ceiling shows (its finish material's
                  #     surface pattern), before a legend row's
MISSING = u"[Chờ bổ sung]"

SCALE = 50                       # legend scale (P5 legends are 1:50)
COL_MM = (18.0, 20.0, 58.0)      # code | sample | description (paper mm); P5 legend 17.6 | 20 | 78, narrowed to
                                 # the ~100 mm free under the keyplan on ACD.04.11 (Cần xác nhận lại)
TITLE_H = 8.0                    # section title row
HEAD_H = 6.0                     # header row (Ký hiệu | Ghi chú)
ROW_MIN = 7.0                    # data row, taller when the description wraps
PAD = 1.2                        # text inset from the cell lines
SAMPLE_W, SAMPLE_H = 16.0, 5.2   # line / fill sample (P5: 16 mm line, 16 x 5.2 mm fill)
GAP_UNDER_KEYPLAN = 5.0          # legend top this far under the keyplan viewport (paper mm)

TXT_CODE = u"AV_Text 2.5mm_Arial 0.8"
TXT_DESC = u"AV_Text 2.2mm_Arial_0.8"
TXT_TITLE = u"AV_Text 2.2mm_Arial đậm"
LINE_GRID = (u"0", u"<Thin Lines>")
LINE_BOX = (u"AV.Nét Thấy.W1", u"<Thin Lines>")

SECTIONS = (                     # order of the user's sample sheet (LT01): walls, skirting, ceiling, floor
    ("wall_types", u"GHI CHÚ TƯỜNG XÂY"),
    ("walls", u"GHI CHÚ HOÀN THIỆN TƯỜNG XÂY"),        # tagged wall finishes (user 2026-11-06)
    ("skirting", u"GHI CHÚ HOÀN THIỆN CHÂN TƯỜNG"),
    ("ceilings", u"GHI CHÚ HOÀN THIỆN TRẦN"),
    ("floors", u"GHI CHÚ HOÀN THIỆN SÀN"),
    # user 2026-11-06: "Ghi chú vlht should be just Ghi chú and contain ceiling devices shown and symbol key
    # explanation like the base i sent" (sample LT01: GHI CHÚ THIẾT BỊ TRẦN, then the symbol key)
    ("devices", u"GHI CHÚ THIẾT BỊ TRẦN"),
    ("key", u"BẢNG KÝ HIỆU"),                       # title Cần xác nhận lại (sample: 'BẢNG KÝ HIỆU GHI CHÚ ...')
)
SECTION_HEAD = {"wall_types": (u"Kí hiệu", u"Loại"),     # the sample sheet's headers
                "devices": (u"KÝ HIỆU", u"TÊN THIẾT BỊ")}
# sections of tagged finish codes (skirting has its own line sample). User 2026-11-05: the masonry section lists
# "all wall shown", one row per material -> "wall_types" (wall_hatches). User 2026-11-06 ("ive added wall finish
# annotation, can the tool add that"): the tagged wall finishes (keynote tags on walls, WF-xx) are back as their
# own section "walls", after the masonry one, as on the sample sheet.
CODE_KINDS = ("walls", "ceilings", "floors")
HEAD = (u"Ký hiệu", u"Ghi chú")
CODE_RE = re.compile(u"^[A-Z]{1,4}-?\\d{1,3}[A-Z]?$")


def iv(i):
    try:
        return int(i.Value)
    except Exception:
        return int(i.IntegerValue)


def eid(n):
    from System import Int64
    return DB.ElementId(Int64(int(n)))


def nfc(s):
    import unicodedata
    return unicodedata.normalize("NFC", s or u"")


def type_name(t):
    try:
        p = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
        return nfc(p.AsString()) if p is not None else u""
    except Exception:
        return u""


def fill_types_by_code(doc):
    """{CODE: FilledRegionType id} for the fill region types named exactly like a finish code (P5: 'FT-01',
    'Fp-03', 'FT-01G' ...). User 2026-11-05: FT-01 must use its own fill type 'FT-01' (it was drawn empty
    because no legend row had FT-01). A type named like the code wins over a legend row's fill."""
    out = {}
    for t in DB.FilteredElementCollector(doc).OfClass(DB.FilledRegionType):
        n = type_name(t).strip().upper()
        if n and CODE_RE.match(n) and n not in out:
            out[n] = t.Id
    return out


# ---------------------------------------------------------------------------
# speed (user 2026-11-07: "tighten up the rule and the code to optimize time"): one run reads each thing once
# ---------------------------------------------------------------------------
_RUN = {}


def run_reset():
    """Start of a legend build: forget what the last run read (the model may have changed)."""
    _RUN.clear()


def _owned(doc, view, cls):
    """The view's own annotations of a class (tags, text notes, detail lines, spot dimensions), read once per run.
    OwnedByView skips Revit's visibility pass, which a view collector runs every time (3.5-7 s on a view Revit
    has not drawn yet, see av_autodim.host_in_view). Annotations belong to their view, so the result is the same."""
    key = ("owned", iv(view.Id), cls.__name__)
    got = _RUN.get(key)
    if got is None:
        got = list(DB.FilteredElementCollector(doc).OwnedByView(view.Id).OfClass(cls))
        _RUN[key] = got
    return got


def _tag_host(doc, tag):
    """The element a tag is on (host or linked), read once per run (collect and key_items both need it)."""
    key = ("host", iv(tag.Id))
    if key in _RUN:
        return _RUN[key]
    el = None
    try:
        for le in tag.GetTaggedElementIds():
            li = le.LinkInstanceId
            if li is not None and iv(li) > 0:
                el = doc.GetElement(li).GetLinkDocument().GetElement(le.LinkedElementId)
            else:
                el = doc.GetElement(le.HostElementId)
            break
    except Exception:
        el = None
    _RUN[key] = el
    return el


def _legend_texts(doc):
    """{legend view id: [text notes]} for every legend of the model, read once per run (lookup, hatch_lookup and
    device_lookup each walked every text note of the model: three passes on P5)."""
    got = _RUN.get("legend_texts")
    if got is None:
        ids = set()
        for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
            try:
                if v.ViewType == DB.ViewType.Legend and not v.IsTemplate:
                    ids.add(iv(v.Id))
            except Exception:
                continue
        got = {}
        for e in DB.FilteredElementCollector(doc).OfClass(DB.TextNote):
            try:
                k = iv(e.OwnerViewId)
            except Exception:
                continue
            if k in ids:
                got.setdefault(k, []).append(e)
        _RUN["legend_texts"] = got
    return got


def natural(s):
    out = []
    for part in re.split(u"(\\d+)", s or u""):
        out.append((0, int(part), u"") if part.isdigit() else (1, 0, part))
    return out


# ---------------------------------------------------------------------------
# 1. what the sheet's lát sàn views annotate
# ---------------------------------------------------------------------------
TAG_BICS = ("OST_KeynoteTags", "OST_FloorTags", "OST_CeilingTags")
HOST_KIND = (("OST_Floors", "floors"), ("OST_Walls", "walls"), ("OST_Ceilings", "ceilings"))
CODE_END_RE = re.compile(u"([A-Z]{1,4}-?\\d{1,3}[A-Z]?)\\s*$")


def _type_str(el, bip):
    try:
        t = el.Document.GetElement(el.GetTypeId())
        p = t.get_Parameter(bip) if t is not None else None
        return nfc(p.AsString()).strip() if p is not None and p.AsString() else u""
    except Exception:
        return u""


def _tag_code(tag, host):
    """The finish code a tag shows: its text when that is a code (keynote / floor tags), else the tagged
    element's type keynote (P5 ceiling tag 'Tag Tran_H' shows '2450.00' + 'CG-01'), else a code at the end of
    the text."""
    s = nfc(tag.TagText).strip()
    if CODE_RE.match(s.upper()):
        return s
    # the code printed at the end of the tag first (P5 A-04.02, 2026-11-06: tag '2450.00CG-01' on a ceiling
    # whose type Keynote is CT-01; the legend must match the drawing), the type Keynote only as a fallback
    m = CODE_END_RE.search(s.upper().replace(u"\r", u" ").replace(u"\n", u" "))
    if m:
        return m.group(1)
    k = _type_str(host, DB.BuiltInParameter.KEYNOTE_PARAM)
    if k and CODE_RE.match(k.upper()):
        return k
    return u""


def collect(doc, view_ids, near_mm=30.0, skirt_view_ids=None):
    """{"floors" / "walls" / "ceilings": [code...], "skirting": [(code, line style name)...],
    "type_desc": {code: the tagged type's Description}}, sorted by code.
    Codes come only from tags (user 2026-11-05: "Tagged only"): keynote / floor / ceiling tags on floors, walls
    (wall finishes, TƯỜNG XÂY views) and ceilings (TRẦN views). Skirting notes are read only in
    `skirt_view_ids` (the lát sàn views; default: all), since other views have leader notes that aren't skirting."""
    got = {"floors": [], "walls": [], "ceilings": []}
    skirts, tdesc, surf, placeholders = [], {}, {}, []
    tag_cats = set()
    for b in TAG_BICS:
        try:
            tag_cats.add(int(getattr(DB.BuiltInCategory, b)))
        except Exception:
            pass
    host_kind = {}
    for b, k in HOST_KIND:
        host_kind[int(getattr(DB.BuiltInCategory, b))] = k
    skirt_ids = set(int(x) for x in (skirt_view_ids if skirt_view_ids is not None else view_ids))
    for vid in view_ids:
        view = doc.GetElement(eid(vid))
        if view is None:
            continue
        for t in _owned(doc, view, DB.IndependentTag):
            try:
                if t.Category is None or iv(t.Category.Id) not in tag_cats:
                    continue
                el = _tag_host(doc, t)
                if el is None or el.Category is None or iv(el.Category.Id) not in host_kind:
                    continue
                host, kind = el, host_kind[iv(el.Category.Id)]
                code = _tag_code(t, host)
                if code and code not in got[kind]:
                    got[kind].append(code)
                    if kind == "ceilings":
                        k = _ceiling_hatch(host)
                        if k is not None:
                            surf[code.upper()] = k
                    # the tagged type's own Description: second source after the legends
                    d = _type_str(host, DB.BuiltInParameter.ALL_MODEL_DESCRIPTION)
                    if d and code.upper() not in tdesc:
                        tdesc[code.upper()] = d
            except Exception:
                continue
        if int(vid) not in skirt_ids:
            continue
        lines = []
        for e in _owned(doc, view, DB.CurveElement):
            try:
                if isinstance(e.GeometryCurve, DB.Line):
                    c = e.GeometryCurve
                    lines.append((c.GetEndPoint(0), c.GetEndPoint(1), nfc(e.LineStyle.Name)))
            except Exception:
                continue
        for tn in _owned(doc, view, DB.TextNote):
            try:
                code = nfc(tn.Text).strip()
                for ld in tn.GetLeaders():
                    best = None
                    for a, b, st in lines:
                        d = _seg_dist(ld.End, a, b)
                        if d <= near_mm / FT and (best is None or d < best[0]):
                            best = (d, st)
                    if best is not None and code and MISSING in code:
                        # a skirting note still reading '[Chờ bổ sung]' has no code to list (2026-11-05: two
                        # such notes on ACD.04.11 made a '[Chờ bổ sung]' row): counted and reported instead
                        # 2026-11-16 (user: "Show it as [Chờ bổ sung]"): the row is kept with the line sample and
                        # the placeholder as its code, one row per line style, so the missing code shows
                        placeholders.append(iv(tn.Id))
                        if (MISSING, best[1]) not in skirts:
                            skirts.append((MISSING, best[1]))
                    elif best is not None and code and (code, best[1]) not in skirts:
                        skirts.append((code, best[1]))
            except Exception:
                continue
    for k in got:
        got[k].sort(key=natural)
    skirts.sort(key=lambda r: natural(r[0]))
    got["skirting"] = skirts
    got["type_desc"] = tdesc
    got["surface"] = surf
    got["skirt_placeholders"] = placeholders
    return got


def _ceiling_hatch(el):
    """The hatch a ceiling shows in the TRẦN plan: the surface pattern of its lowest layer's material (the
    finish facing the room), else of any layer. P5 CG-01 'A_Thạch cao': layer 'A_Ceiling XX', surface
    'A_Ceiling xx' = fill type 'Tran thach cao khung xuong trim' (user 2026-11-05: the legend's 'Tran nhôm',
    copied from P5's 'GHI CHÚ HOÀN THIỆN TRẦN HẦM', was wrong)."""
    try:
        d = el.Document
        cs = d.GetElement(el.GetTypeId()).GetCompoundStructure()
    except Exception:
        return None
    if cs is None:
        return None
    for i in reversed(range(cs.LayerCount)):        # the last layer is the bottom (room) side
        try:
            m = d.GetElement(cs.GetMaterialId(i))
        except Exception:
            m = None
        if m is None:
            continue
        k = hatch_key(d, m.SurfaceForegroundPatternId, m.SurfaceBackgroundPatternId)
        if k != (None, None):
            return k
    return None


def fill_type_by_hatch(doc, key):
    """A fill region type drawing that hatch ('AV_' names first, then the oldest), or None."""
    ts = []
    for t in DB.FilteredElementCollector(doc).OfClass(DB.FilledRegionType):
        if hatch_key(doc, t.ForegroundPatternId, t.BackgroundPatternId) == key:
            ts.append(t)
    if not ts:
        return None
    ts.sort(key=lambda t: (0 if type_name(t).upper().startswith(u"AV_") else 1, iv(t.Id)))
    return ts[0].Id


def _seg_dist(p, a, b):
    ab = DB.XYZ(b.X - a.X, b.Y - a.Y, 0)
    L2 = ab.X * ab.X + ab.Y * ab.Y
    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((p.X - a.X) * ab.X + (p.Y - a.Y) * ab.Y) / L2))
    dx, dy = p.X - (a.X + ab.X * t), p.Y - (a.Y + ab.Y * t)
    return (dx * dx + dy * dy) ** 0.5


# ---------------------------------------------------------------------------
# 2. descriptions + samples from the legends already in the model
# ---------------------------------------------------------------------------
def lookup(doc, want_codes=None, want_styles=None, skip_view_ids=()):
    """{"codes": {code: {"desc", "fill"(FilledRegionType id or None), "src"(legend name)}},
        "styles": {line style name: desc}}. Rows: a code text (or a short sample line) with a description text
    to its right on the same row (rows overlap vertically). Lát sàn legends are read first.
    want_codes / want_styles: stop as soon as all are found, and read a legend's lines / fills only when its
    texts hold a wanted code (P5 has ~250 legends, some with 9,000+ items: reading all took ~90 s)."""
    codes, styles = {}, {}
    want_c = set([c.upper() for c in (want_codes or [])]) if want_codes is not None else None
    want_s = set(want_styles or []) if want_styles is not None else None
    views = []
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        try:
            if v.ViewType == DB.ViewType.Legend and not v.IsTemplate and iv(v.Id) not in skip_view_ids:
                nm = _plain(v.Name)
                rank = 0 if (u"lat san" in nm or u"san hoan thien" in nm or u"hoan thien san" in nm) else \
                    (1 if u"vlht" in nm or u"ghi chu" in nm else 2)
                views.append((rank, v))
        except Exception:
            continue
    views.sort(key=lambda r: r[0])
    # every text note of the model in ONE pass, sorted by legend (a view collector per legend was 57 s on P5)
    legend_ids = set([iv(v.Id) for _r, v in views])
    all_texts = _legend_texts(doc)
    by_view = {}
    for k in legend_ids:
        if k in all_texts:
            by_view[k] = all_texts[k]
    for _r, v in views:
        if want_c is not None and want_s is not None and \
                not (want_c - set(codes.keys())) and not (want_s - set(styles.keys())):
            break                                   # everything wanted is found
        s = float(v.Scale or 1)
        texts, fills, shorts = [], [], []
        notes = by_view.get(iv(v.Id)) or []
        if not notes:
            continue
        if want_c is not None:
            # strings first (cheap); a text's box makes Revit draw the legend, so boxes only where needed
            hit = False
            for e in notes:
                try:
                    t = nfc(e.Text).strip().upper()
                except Exception:
                    continue
                if t in want_c and t not in codes:
                    hit = True
                    break
            # a line style is looked for only in lát sàn legends: a style no legend describes (A-Hidden) would
            # otherwise make many legends be read
            need_styles = want_s is not None and bool(want_s - set(styles.keys())) and _r == 0
            if not hit and not need_styles:
                continue
        for e in notes:
            try:
                bb = e.get_BoundingBox(v)
                if bb is not None:
                    texts.append((nfc(e.Text).strip(), bb.Min.X * FT / s, bb.Max.Y * FT / s, bb.Min.Y * FT / s))
            except Exception:
                continue
        for e in DB.FilteredElementCollector(doc, v.Id).WhereElementIsNotElementType():
            try:
                if isinstance(e, DB.TextNote):
                    continue
                elif isinstance(e, DB.FilledRegion):
                    bb = e.get_BoundingBox(v)
                    if bb is not None:
                        fills.append((e.GetTypeId(), bb.Min.X * FT / s, bb.Max.X * FT / s,
                                      bb.Min.Y * FT / s, bb.Max.Y * FT / s))
                elif isinstance(e, DB.CurveElement) and isinstance(e.GeometryCurve, DB.Line):
                    c = e.GeometryCurve
                    a, b = c.GetEndPoint(0), c.GetEndPoint(1)
                    L = c.Length * FT / s
                    if abs(a.Y - b.Y) * FT / s < 0.1 and 6.0 <= L <= 30.0:
                        shorts.append((nfc(e.LineStyle.Name), min(a.X, b.X) * FT / s, max(a.X, b.X) * FT / s,
                                       a.Y * FT / s))
            except Exception:
                continue

        def desc_right_of(x, y_top, y_bot):
            """The nearest text to the right on the same row. None when that text is our own '[Chờ bổ sung]'
            placeholder or a symbol-key label (the row is a key row, e.g. 'CG-02 <- Tên loại trần')."""
            best = None
            for t, tx, ttop, tbot in texts:
                if tx <= x + 1.0 or CODE_RE.match(t):
                    continue
                if ttop < y_bot - 0.5 or tbot > y_top + 0.5:      # no vertical overlap with the row
                    continue
                if ttop > y_top + DESC_TOP_MM:      # a tall note that starts rows above (P5 'Ghi chú chung')
                    continue
                if best is None or tx < best[1]:
                    best = (t, tx)
            if best is None or MISSING in nfc(best[0]) or _is_key_label(best[0]):
                return None
            return best[0]

        for t, tx, ttop, tbot in texts:
            key = t.upper()
            if not CODE_RE.match(key) or key in codes:
                continue
            d = desc_right_of(tx, ttop, tbot)
            if not d:
                continue
            fill = None
            for fid, fx0, fx1, fy0, fy1 in fills:
                if fy0 <= (ttop + tbot) / 2.0 <= fy1 + 1.0 and fx0 >= tx - 1.0:
                    fill = fid
            codes[key] = {"desc": d, "fill": fill, "src": nfc(v.Name)}
        for st, x0, x1, y in shorts:
            if st in styles:
                continue
            d = desc_right_of(x1, y + 2.5, y - 2.5)
            if d:
                styles[st] = d
    return {"codes": codes, "styles": styles}


# ---------------------------------------------------------------------------
# 2b. walls shown (user 2026-11-05: "with wall type, make legend of all wall shown instead", one row per
#     material): the cut hatch of each wall's core material in the sheet's TƯỜNG XÂY plans; finish cladding left out
# ---------------------------------------------------------------------------
def _pat_name(d, pid):
    try:
        if pid is None or iv(pid) <= 0:
            return None
        p = d.GetElement(pid)
        return nfc(p.Name) if p is not None else None
    except Exception:
        return None


def _core_material(w):
    """The material of the wall's thickest core layer (else its thickest layer)."""
    try:
        cs = w.WallType.GetCompoundStructure()
    except Exception:
        cs = None
    if cs is None:
        return None
    n = cs.LayerCount
    rng = list(range(n))
    try:
        a, b = cs.GetFirstCoreLayerIndex(), cs.GetLastCoreLayerIndex()
        if 0 <= a <= b < n:
            rng = list(range(a, b + 1))
    except Exception:
        pass
    best = None
    for i in rng:
        if best is None or cs.GetLayerWidth(i) > cs.GetLayerWidth(best):
            best = i
    if best is None:
        return None
    try:
        return w.Document.GetElement(cs.GetMaterialId(best))
    except Exception:
        return None


def hatch_key(d, fg_id, bg_id):
    return (_pat_name(d, fg_id), _pat_name(d, bg_id))


def wall_hatches(doc, view_ids):
    """[(hatch key (foreground, background pattern names), {"materials": [...], "n": walls})], most walls first.
    Walls shown in the views (host + links, the linked ones only where they cross the cut plane and the crop),
    basic walls only, finish cladding left out. Rows are grouped by the hatch seen in the plan: two materials
    with the same cut hatch (P5: AV_GachNung_Dac and AV_GachNung_Rong, both 'Diagonal down 1MM') make one row."""
    import av_autodim as AD
    groups, order = {}, []
    for vid in view_ids:
        view = doc.GetElement(eid(vid))
        if view is None:
            continue
        try:
            z = AD.cut_z(view)
            crop = AD.crop_xy(view)
            srcs = AD.sources(doc, view, True)
        except Exception:
            continue
        for src in srcs:
            try:
                walls = list(src.collector(view).OfClass(DB.Wall))
            except Exception:
                continue
            for w in walls:
                try:
                    if w.WallType.Kind != DB.WallKind.Basic:
                        continue
                    if src.link is not None and not AD.link_elem_in_view(src, w, z, crop):
                        continue
                    if AD.is_finish_wall(w):
                        continue
                    m = _core_material(w)
                    if m is None:
                        continue
                    key = hatch_key(m.Document, m.CutForegroundPatternId, m.CutBackgroundPatternId)
                    if key == (None, None):
                        continue
                    g = groups.get(key)
                    if g is None:
                        g = groups[key] = {"materials": [], "n": 0}
                        order.append(key)
                    g["n"] += 1
                    mn = nfc(m.Name)
                    if mn not in g["materials"]:
                        g["materials"].append(mn)
                except Exception:
                    continue
    order.sort(key=lambda k: -groups[k]["n"])
    return [(k, groups[k]) for k in order]


def hatch_lookup(doc, keys):
    """{hatch key: {"desc", "fill", "src"}} from the legends: a fill region of that hatch with a description text
    to its right on the same row (P5 'CD.08 GHI CHÚ VLHT': 1-HachGachDacNung | 'Tường xây gạch', AV_Hatch BTCT |
    'Bê tông cốt thép'). Legends named '... tường xây' first. A hatch no legend describes: desc None and the
    fill = a fill region type with that hatch ('AV_' names first)."""
    want = set(keys)
    type_key, by_key = {}, {}
    for t in DB.FilteredElementCollector(doc).OfClass(DB.FilledRegionType):
        k = hatch_key(doc, t.ForegroundPatternId, t.BackgroundPatternId)
        type_key[iv(t.Id)] = k
        by_key.setdefault(k, []).append(t)
    views = []
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        try:
            if v.ViewType == DB.ViewType.Legend and not v.IsTemplate:
                nm = _plain(v.Name)
                rank = 0 if u"tuong xay" in nm else (1 if (u"vlht" in nm or u"ghi chu" in nm) else 2)
                views.append((rank, v))
        except Exception:
            continue
    views.sort(key=lambda r: r[0])
    legend_ids = set([iv(v.Id) for _r, v in views])
    fills = {}
    for e in DB.FilteredElementCollector(doc).OfClass(DB.FilledRegion):
        try:
            k = iv(e.OwnerViewId)
            if k in legend_ids and type_key.get(iv(e.GetTypeId())) in want:
                fills.setdefault(k, []).append(e)
        except Exception:
            continue
    notes = {}
    if fills:
        all_texts = _legend_texts(doc)
        for k in fills:
            if k in all_texts:
                notes[k] = all_texts[k]
    out = {}
    for _r, v in views:
        if not (want - set(out.keys())):
            break
        fl = fills.get(iv(v.Id))
        if not fl or not notes.get(iv(v.Id)):
            continue
        s = float(v.Scale or 1)
        texts = []
        for e in notes[iv(v.Id)]:
            try:
                bb = e.get_BoundingBox(v)
                if bb is not None:
                    texts.append((nfc(e.Text).strip(), bb.Min.X * FT / s, bb.Max.Y * FT / s, bb.Min.Y * FT / s))
            except Exception:
                continue
        for e in fl:
            key = type_key.get(iv(e.GetTypeId()))
            if key in out:
                continue
            bb = e.get_BoundingBox(v)
            if bb is None:
                continue
            x1, yt, yb = bb.Max.X * FT / s, bb.Max.Y * FT / s, bb.Min.Y * FT / s
            best = None
            for t, tx, ttop, tbot in texts:
                if not t or tx <= x1 - 0.5 or CODE_RE.match(t.upper()):
                    continue          # a code next to the hatch (P5 'W02') is not the description
                if ttop < yb - 0.5 or tbot > yt + 0.5 or ttop > yt + DESC_TOP_MM:
                    continue
                if best is None or tx < best[1]:
                    best = (t, tx)
            if best is None or MISSING in nfc(best[0]) or _is_key_label(best[0]):
                continue
            out[key] = {"desc": best[0], "fill": e.GetTypeId(), "src": nfc(v.Name)}
    for k in want:
        if k in out:
            continue
        ts = by_key.get(k) or []
        ts.sort(key=lambda t: (0 if type_name(t).upper().startswith(u"AV_") else 1, iv(t.Id)))
        out[k] = {"desc": None, "fill": ts[0].Id if ts else None, "src": None}
    return out


# ---------------------------------------------------------------------------
# 2c. ceiling devices shown (user 2026-11-06: "contain ceiling devices shown"): the family types of the lights,
#     detectors, sprinklers, air terminals ... in the sheet's TRẦN plans (host + links, inside the crop)
# ---------------------------------------------------------------------------
DEVICE_BICS = ("OST_LightingFixtures", "OST_LightingDevices", "OST_FireAlarmDevices", "OST_Sprinklers",
               "OST_DuctTerminal", "OST_MechanicalEquipment", "OST_CommunicationDevices", "OST_SecurityDevices",
               "OST_DataDevices", "OST_NurseCallDevices", "OST_TelephoneDevices")


def _device_filter():
    """One multi-category filter for all DEVICE_BICS."""
    from System.Collections.Generic import List
    cats = List[DB.BuiltInCategory]()
    for b in DEVICE_BICS:
        try:
            cats.Add(getattr(DB.BuiltInCategory, b))
        except Exception:
            pass
    return DB.ElementMulticategoryFilter(cats)


def _in_crop(src, el, crop):
    """A linked element's box centre (host coordinates) inside the view's crop (box, or its shape)."""
    import av_autodim as AD
    if not crop:
        return True
    bb = el.get_BoundingBox(None)
    if bb is None:
        return False
    c = src.tr.OfPoint((bb.Min + bb.Max) * 0.5)
    if not (crop[0] <= c.X <= crop[2] and crop[1] <= c.Y <= crop[3]):
        return False
    poly = getattr(crop, "poly", None)
    if poly:
        try:
            return AD._pip(DB.XYZ(c.X, c.Y, 0), poly)
        except Exception:
            return True
    return True


def devices_shown(doc, view_ids):
    """[((family, type), {"n": count, "cat": category})] of the ceiling devices shown in the views, most first."""
    import av_autodim as AD
    groups, order = {}, []
    levels = sorted([lv.Elevation for lv in DB.FilteredElementCollector(doc).OfClass(DB.Level)])
    for vid in view_ids:
        view = doc.GetElement(eid(vid))
        if view is None:
            continue
        try:
            crop = AD.crop_xy(view)
            srcs = AD.sources(doc, view, True)
            z_cut = AD.cut_z(view)
            lz = view.GenLevel.Elevation if view.GenLevel is not None else z_cut
            # up to the plan's own view range top (P5 A-04.02 HẦM 2: lights 5.5 m up, above HẦM 1, shown);
            # else the next level
            z_top = None
            try:
                vr = view.GetViewRange()
                tl = doc.GetElement(vr.GetLevelId(DB.PlanViewPlane.TopClipPlane))
                if tl is not None:
                    z_top = tl.Elevation + vr.GetOffset(DB.PlanViewPlane.TopClipPlane)
            except Exception:
                z_top = None
            if z_top is None or z_top <= z_cut:
                for e0 in levels:
                    if e0 > lz + 0.1:
                        z_top = e0
                        break
            if z_top is None or z_top <= z_cut:
                z_top = lz + 6000.0 / FT
        except Exception:
            continue
        for src in srcs:
            if True:
                # one search per source for all device categories (was one per category: 11 x per plan and link).
                # This model's own devices: a box filter (crop x cut plane..view range top) instead of the view
                # collector, whose visibility pass took 6.7 s on A.CD.14.03 TRẦN (2026-11-07)
                try:
                    if src.link is None:
                        col = DB.FilteredElementCollector(doc)
                        if crop:
                            col = col.WherePasses(DB.BoundingBoxIntersectsFilter(DB.Outline(
                                DB.XYZ(crop[0], crop[1], z_cut), DB.XYZ(crop[2], crop[3], z_top))))
                    else:
                        col = src.collector(view, floor=True)
                    els = list(col.WherePasses(_device_filter()).WhereElementIsNotElementType())
                except Exception:
                    continue
                for el in els:
                    try:
                        if src.link is not None and not _in_crop(src, el, crop):
                            continue
                        # a ceiling device hangs between the cut plane and the next level (P5 ACD.04.11: a wall
                        # cabinet 'AV_TuCuuHoa 840' standing on the floor, and one of the floor above, were listed)
                        bb = el.get_BoundingBox(None)
                        if bb is None:
                            continue
                        zc = src.tr.OfPoint((bb.Min + bb.Max) * 0.5).Z
                        if not (z_cut <= zc < z_top):
                            continue
                        t = src.doc.GetElement(el.GetTypeId())
                        if t is None:
                            continue
                        key = (nfc(getattr(t, "FamilyName", u"")), type_name(t))
                        g = groups.get(key)
                        if g is None:
                            g = groups[key] = {"n": 0, "cat": el.Category.Name if el.Category else u""}
                            order.append(key)
                        g["n"] += 1
                    except Exception:
                        continue
    order.sort(key=lambda k: -groups[k]["n"])
    return [(k, groups[k]) for k in order]


LC_ROW_MAX_MM = 20.0    # (v0.8 only, no longer used: big symbols are kept, user 2026-11-06)
DEVICE_ROW_TOL_MM = 3.0  # paper mm: a device's name is the text whose middle is this close to the symbol's


def device_lookup(doc, keys):
    """{(family, type): {"sample", "desc", "src"}} for the devices.
    1. a P5 legend row with a legend component of that family type: its symbol is copied and the text to its
       right is the name (P5 'Ghi chu MB tran': 'Đầu phun quay xuống : D90' | 'Đầu phun Sprinkler'); legends
       whose name has 'trần' first;
    2. else the family type loaded in this model: a legend component copied and switched to it, name None;
    3. else no symbol, name None (the type is only in a link)."""
    want = set(keys)
    lcs, seed = {}, None
    for e in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_LegendComponents) \
            .WhereElementIsNotElementType():
        try:
            p = e.get_Parameter(DB.BuiltInParameter.LEGEND_COMPONENT)
            t = doc.GetElement(p.AsElementId()) if p is not None else None
            if seed is None:
                seed = (e.OwnerViewId, e.Id)
            if t is None:
                continue
            k = (nfc(getattr(t, "FamilyName", u"")), type_name(t))
            if k in want:
                lcs.setdefault(k, []).append(e)
        except Exception:
            continue
    rank = {}
    names = {}
    for k, els in lcs.items():
        for e in els:
            vk = iv(e.OwnerViewId)
            if vk not in rank:
                v = doc.GetElement(e.OwnerViewId)
                nm = _plain(v.Name) if v is not None else u""
                names[vk] = nfc(v.Name) if v is not None else u""
                # this tool's own legends first: they hold the user's corrections (D120 'Đèn Downlight âm trần')
                rank[vk] = -1 if nm.startswith(u"ghi chu ") else \
                    (0 if u"tran" in nm else (1 if (u"ghi chu" in nm or u"ky hieu" in nm or u"vlht" in nm) else 2))
    texts = {}
    if lcs:
        all_texts = _legend_texts(doc)
        for k in rank.keys():
            if k in all_texts:
                texts[k] = all_texts[k]
    out = {}
    for k in want:
        cands = sorted(lcs.get(k) or [], key=lambda e: (rank.get(iv(e.OwnerViewId), 9), iv(e.Id)))
        hit = None
        for e in cands:
            v = doc.GetElement(e.OwnerViewId)
            s = float(v.Scale or 1)
            bb = e.get_BoundingBox(v)
            if bb is None:
                continue
            x1, yt, yb = bb.Max.X * FT / s, bb.Max.Y * FT / s, bb.Min.Y * FT / s
            # a symbol's box can be far bigger than what it draws (P5 D120: 60 mm): its row is the text level with
            # the box centre (the user centred D120 in its row on ACD.04.11, 2026-11-06)
            yc = (yt + yb) / 2.0
            best = None
            for tn in texts.get(iv(v.Id)) or []:
                try:
                    tb = tn.get_BoundingBox(v)
                    t = nfc(tn.Text).strip()
                    tx, ttop, tbot = tb.Min.X * FT / s, tb.Max.Y * FT / s, tb.Min.Y * FT / s
                except Exception:
                    continue
                if not t or tx <= x1 - 0.5 or CODE_RE.match(t.upper()):
                    continue
                if ttop < yb - 1.0 or tbot > yt + 1.0 or ttop > yt + DESC_TOP_MM:
                    continue
                # the text level with the symbol: a symbol can span two text rows (P5 'Ghi chu MB tran':
                # 'Báo cháy can ho' got the row below, 'Đèn Led Downlight âm trần')
                dy = abs((ttop + tbot) / 2.0 - yc)
                if dy > DEVICE_ROW_TOL_MM:
                    continue
                if best is None or (dy, tx) < (best[2], best[1]):
                    best = (t, tx, dy)
            if best is not None and not _is_key_label(best[0]) and MISSING not in best[0]:
                hit = {"sample": {"copy": (e.OwnerViewId, e.Id)}, "desc": best[0], "src": names.get(iv(v.Id))}
                break
            if hit is None:
                hit = {"sample": {"copy": (e.OwnerViewId, e.Id)}, "desc": None, "src": names.get(iv(v.Id))}
        if hit is None and seed is not None:
            for s in DB.FilteredElementCollector(doc).OfClass(DB.FamilySymbol):
                try:
                    if (nfc(s.FamilyName), type_name(s)) == k:
                        hit = {"sample": {"seed": seed, "type": s.Id}, "desc": None, "src": None}
                        break
                except Exception:
                    continue
        out[k] = hit or {"sample": None, "desc": None, "src": None}
    return out


# ---------------------------------------------------------------------------
# 2d. symbol key (user 2026-11-06: "symbol key explanation like the base i sent", then "Key: draw, not copy"):
#     one row per tag type used on the sheet's finish plans, the tag family itself placed in the legend (as P5's
#     CD.08 key does with its ceiling tag), an arrow to each label's meaning. Meanings: the sample sheet LT01
#     (ceiling tag, door tag, floor / wall finish names); 'Tên loại trần' from P5 CD.08.
# ---------------------------------------------------------------------------
KEY_MEANING = {
    ("keynote", "floors"): [u"Tên loại sàn hoàn thiện"],
    ("keynote", "walls"): [u"Tên loại vật liệu tường hoàn thiện"],
    ("keynote", "ceilings"): [u"Tên loại trần"],
    ("floor_tag", "floors"): [u"Tên loại sàn hoàn thiện"],
    ("ceiling_tag", "ceilings"): [u"Kí hiệu vật liệu", u"Cao độ trần (so với sàn thô kết cấu)"],
    ("door_tag", "doors"): [u"Cao độ lỗ mở (so với sàn thô kết cấu)", u"Cao độ bậu cửa (so với sàn thô kết cấu)"],
}
KEY_NOTE = {("door_tag", "doors"): u"Lưu ý: Cao độ bậu cửa và lỗ mở là kích thước thô"}
# keynote tags are drawn (see build_legend): wall finish in a box, floor finish in a diamond (sample LT01 / CD.08)
KEY_DIAMOND_MM = 9.0    # user's correction on ACD.04.11 (2026-11-06): 15.6 x 9 narrowed to 9 x 9
KEY_SHAPE = {("keynote", "walls"): "box", ("keynote", "ceilings"): "box", ("keynote", "floors"): "diamond",
             ("floor_tag", "floors"): "diamond"}
KEY_ORDER = [("keynote", "walls"), ("ceiling_tag", "ceilings"), ("keynote", "ceilings"), ("keynote", "floors"),
             ("floor_tag", "floors"), ("door_tag", "doors")]


def key_items(doc, view_ids):
    """[(kind, tag type id, {"code": first code shown, "plan_w": width of a placed tag in mm})] for the tags in
    the views, in KEY_ORDER; plus [names] of the tag kinds with no known meaning."""
    tag_kind = {}
    for b, k in (("OST_KeynoteTags", "keynote"), ("OST_FloorTags", "floor_tag"), ("OST_CeilingTags", "ceiling_tag"),
                 ("OST_DoorTags", "door_tag")):
        try:
            tag_kind[int(getattr(DB.BuiltInCategory, b))] = k
        except Exception:
            pass
    host_kind = {}
    for b, k in (("OST_Floors", "floors"), ("OST_Walls", "walls"), ("OST_Ceilings", "ceilings"), ("OST_Doors", "doors")):
        host_kind[int(getattr(DB.BuiltInCategory, b))] = k
    found, unknown = {}, []
    for vid in view_ids:
        view = doc.GetElement(eid(vid))
        if view is None:
            continue
        for t in _owned(doc, view, DB.IndependentTag):
            try:
                tk = tag_kind.get(iv(t.Category.Id)) if t.Category is not None else None
                if tk is None:
                    continue
                host = _tag_host(doc, t)
                hk = host_kind.get(iv(host.Category.Id)) if host is not None and host.Category is not None else None
                kind = (tk, hk)
                if tk is None or hk is None:
                    continue
                if kind not in KEY_MEANING:
                    n = u"%s on %s" % (t.Category.Name, host.Category.Name)
                    if n not in unknown:
                        unknown.append(n)
                    continue
                if kind in found:
                    continue
                code = _tag_code(t, host) if tk in ("keynote", "floor_tag") else u""
                found[kind] = (t.GetTypeId(), {"code": code})
            except Exception:
                continue
        # spot elevations (user 2026-11-06: "add the legend for spot elevation too"): one row per spot type
        for s in _owned(doc, view, DB.SpotDimension):
            try:
                st = doc.GetElement(s.GetTypeId())
                sym = _spot_param(st, "SPOT_ELEV_SYMBOL", u"Symbol", True)
                if sym is None:
                    continue                    # a spot slope / coordinate: no elevation symbol
                kind = ("spot", iv(st.Id))
                if kind in found:
                    continue
                ind = [x for x in (_spot_param(st, "SPOT_ELEV_IND_TOP", u"Top Indicator"),
                                   _spot_param(st, "SPOT_ELEV_IND_BOTTOM", u"Bottom Indicator")) if x]
                found[kind] = (sym, {"ind": ind})
            except Exception:
                continue
    out = []
    for kind in KEY_ORDER:
        if kind in found:
            out.append((kind, found[kind][0], found[kind][1]))
    for kind in sorted([k for k in found if k[0] == "spot"]):
        out.insert(len([o for o in out if o[0] != ("door_tag", "doors")]), (kind, found[kind][0], found[kind][1]))
    return out, unknown


# spot elevation indicators -> meaning (sample sheet LT01: 'FFL <- Cốt sàn hoàn thiện', 'SFL <- Cốt sàn thô')
SPOT_MEANING = {u"FFL": u"Cốt sàn hoàn thiện", u"SFL": u"Cốt sàn thô"}


def _spot_param(st, bip_name, ui_name, as_id=False):
    """A spot elevation type's text (indicator) or element id (symbol): built-in parameter first, then by name."""
    p = None
    try:
        p = st.get_Parameter(getattr(DB.BuiltInParameter, bip_name))
    except Exception:
        p = None
    if p is None:
        try:
            p = st.LookupParameter(ui_name)
        except Exception:
            p = None
    if p is None:
        return None
    if as_id:
        i = p.AsElementId()
        return i if i is not None and iv(i) > 0 else None
    return nfc(p.AsString() or u"").strip() or None


KEY_LABELS = (u"ten loai", u"ky hieu", u"ki hieu", u"cao do")
DESC_TOP_MM = 8.0       # paper mm: a description starts at most this far above its code's top (a wrapped
                        # description in our own legends starts ~4 mm above the centred code)


def _is_key_label(t):
    """A symbol-key label, not a description: P5 'ky hieu, ghi chú_vệ sinh locer tầng 1_H' has 'CG-02' -> 'Tên
    loại trần' (the tag's meaning), the sample sheet 'Tên loại sàn hoàn thiện', 'Cao độ trần ...'."""
    p = _plain(t)
    for k in KEY_LABELS:
        if p.startswith(k):
            return True
    return False


def _plain(s):
    import unicodedata
    s = unicodedata.normalize("NFD", s or u"").replace(u"đ", u"d").replace(u"Đ", u"D")
    out = []
    for ch in s:
        if unicodedata.combining(ch):
            continue
        out.append(ch.lower() if ch.isalnum() else u" ")
    return u" ".join(u"".join(out).split())


# ---------------------------------------------------------------------------
# 3. draw the legend
# ---------------------------------------------------------------------------
def _by_name(doc, cls, names):
    found = {}
    for t in DB.FilteredElementCollector(doc).OfClass(cls):
        found[type_name(t)] = t
    for n in names:
        if n in found:
            return found[n]
    return None


def _line_style(doc, names):
    cat = doc.Settings.Categories.get_Item(DB.BuiltInCategory.OST_Lines)
    subs = {}
    for sc in cat.SubCategories:
        subs[sc.Name] = sc
    for n in names:
        if n in subs:
            return subs[n].GetGraphicsStyle(DB.GraphicsStyleType.Projection)
    return None


CHAR_MM = 1.1   # paper mm per character, on the safe side (2.2 mm Arial, width 0.8: about 0.95 mm)


def _one_line(s, width_mm):
    """True when the text surely fits on one line of that width (no line breaks, short enough)."""
    s = s or u""
    for brk in (u"\r", u"\n", u"\x0b"):
        if brk in s:
            return False
    return len(s) * CHAR_MM <= width_mm


def _arrow_text_type(doc):
    """A text type with a leader arrowhead and no box, Arial 2.2 first (the key's 'text <- symbol' arrows)."""
    best = None
    for t in DB.FilteredElementCollector(doc).OfClass(DB.TextNoteType):
        try:
            ah = t.get_Parameter(DB.BuiltInParameter.LEADER_ARROWHEAD)
            bx = t.get_Parameter(DB.BuiltInParameter.TEXT_BOX_VISIBILITY)
            if ah is None or ah.AsElementId() is None or iv(ah.AsElementId()) <= 0:
                continue
            if bx is not None and bx.AsInteger() != 0:
                continue
            n = type_name(t)
            score = (0 if (u"2.2" in n and u"arial" in n.lower()) else 1, 0 if u"0.8" in n else 1, n)
            if best is None or score < best[0]:
                best = (score, t)
        except Exception:
            continue
    return best[1] if best else None


class Drawer(object):
    """Draws in a legend view in PAPER mm (x right, y up from the legend's top-left corner)."""

    def __init__(self, doc, view):
        self.doc, self.view = doc, view
        self.k = float(view.Scale) / FT          # model feet per paper mm
        self.r, self.u = view.RightDirection, view.UpDirection
        self.grid = _line_style(doc, LINE_GRID)
        self.box = _line_style(doc, LINE_BOX)
        self.t_code = _by_name(doc, DB.TextNoteType, (TXT_CODE, TXT_DESC))
        self.t_desc = _by_name(doc, DB.TextNoteType, (TXT_DESC,))
        self.t_title = _by_name(doc, DB.TextNoteType, (TXT_TITLE, TXT_DESC))
        self.t_arrow = _arrow_text_type(doc)
        self.count = 0

    def p(self, x, y):
        return self.r.Multiply(x * self.k) + self.u.Multiply(y * self.k)

    def line(self, x0, y0, x1, y1, style=None):
        ln = DB.Line.CreateBound(self.p(x0, y0), self.p(x1, y1))
        dc = self.doc.Create.NewDetailCurve(self.view, ln)
        st = style or self.grid
        if st is not None:
            dc.LineStyle = st
        self.count += 1
        return dc

    def text(self, x, y, s, ttype, width_mm, measure=False):
        """Text with its top-left corner at (x, y); returns its height in paper mm. Only `measure` texts make
        Revit regenerate (1-2 s each on P5): one-line texts return a fixed height."""
        opts = DB.TextNoteOptions(ttype.Id)
        opts.HorizontalAlignment = DB.HorizontalTextAlignment.Left
        try:
            opts.VerticalAlignment = DB.VerticalTextAlignment.Top
        except Exception:
            pass
        tn = DB.TextNote.Create(self.doc, self.view.Id, self.p(x, y), width_mm / FT, s, opts)
        self.count += 1
        if measure and _one_line(s, width_mm):
            measure = False         # speed (2026-11-07): a text that surely fits one line needs no regenerate
        if not measure:
            return 3.6
        self.doc.Regenerate()
        bb = tn.get_BoundingBox(self.view)
        if bb is None:
            return 3.6
        return abs((bb.Max - bb.Min).DotProduct(self.u)) / self.k

    def fill(self, x0, y0, x1, y1, type_id):
        from System.Collections.Generic import List
        pts = [self.p(x0, y0), self.p(x1, y0), self.p(x1, y1), self.p(x0, y1)]
        loop = DB.CurveLoop()
        for i in range(4):
            loop.Append(DB.Line.CreateBound(pts[i], pts[(i + 1) % 4]))
        loops = List[DB.CurveLoop]()
        loops.Add(loop)
        DB.FilledRegion.Create(self.doc, type_id, self.view.Id, loops)
        self.count += 1

    def rect(self, x0, y0, x1, y1, style=None):
        self.line(x0, y0, x1, y0, style)
        self.line(x1, y0, x1, y1, style)
        self.line(x1, y1, x0, y1, style)
        self.line(x0, y1, x0, y0, style)

    # --- symbols (devices: legend components; key: the sheet's own tag families) -----------------------
    def symbol(self, sample, x, y):
        """Place a sample symbol near paper (x, y); returns the element or None.
        sample: {"copy": (legend view id, legend component id)} a P5 legend's own row symbol, copied;
                {"seed": (view id, legend component id), "type": family type id} a legend component copied and
                switched to that family type (the API can't create a legend component);
                {"tag": tag family type id} the tag family placed as a family instance (as P5's CD.08 key)."""
        from System.Collections.Generic import List
        try:
            if "tag" in sample:
                sym = self.doc.GetElement(sample["tag"])
                if not sym.IsActive:
                    sym.Activate()
                el = self.doc.Create.NewFamilyInstance(self.p(x, y), sym, self.view)
            else:
                vid, eid_ = sample.get("copy") or sample.get("seed")
                ids = List[DB.ElementId]()
                ids.Add(eid_)
                new = DB.ElementTransformUtils.CopyElements(self.doc.GetElement(vid), ids, self.view,
                                                            DB.Transform.Identity, DB.CopyPasteOptions())
                el = None
                for i in new:
                    el = self.doc.GetElement(i)
                if el is not None and "type" in sample:
                    el.get_Parameter(DB.BuiltInParameter.LEGEND_COMPONENT).Set(sample["type"])
            self.count += 1
            return el
        except Exception:
            return None

    def size(self, el):
        """(w, h, cx, cy) of an element in paper mm (needs a regenerate after placing)."""
        bb = el.get_BoundingBox(self.view)
        if bb is None:
            return 0.0, 0.0, 0.0, 0.0
        a, b = bb.Min, bb.Max
        x0, x1 = sorted([a.DotProduct(self.r) / self.k, b.DotProduct(self.r) / self.k])
        y0, y1 = sorted([a.DotProduct(self.u) / self.k, b.DotProduct(self.u) / self.k])
        return x1 - x0, y1 - y0, (x0 + x1) / 2.0, (y0 + y1) / 2.0

    def move_to(self, el, cx0, cy0, cx, cy):
        DB.ElementTransformUtils.MoveElement(self.doc, el.Id, self.p(cx - cx0, cy - cy0))

    def centred_text(self, x, y, s, ttype):
        opts = DB.TextNoteOptions(ttype.Id)
        opts.HorizontalAlignment = DB.HorizontalTextAlignment.Center
        try:
            opts.VerticalAlignment = DB.VerticalTextAlignment.Middle
        except Exception:
            pass
        DB.TextNote.Create(self.doc, self.view.Id, self.p(x, y), s, opts)
        self.count += 1

    def pointer(self, x, y, s, end_x, end_y, width_mm):
        """A key text at (x, y) (top-left) with a leader to (end_x, end_y), as the sample's arrows
        ('CT-01 <- Kí hiệu vật liệu'). Text type: one with an arrowhead and no box, else the description type."""
        ttype = self.t_arrow or self.t_desc
        opts = DB.TextNoteOptions(ttype.Id)
        opts.HorizontalAlignment = DB.HorizontalTextAlignment.Left
        try:
            opts.VerticalAlignment = DB.VerticalTextAlignment.Top
        except Exception:
            pass
        tn = DB.TextNote.Create(self.doc, self.view.Id, self.p(x, y), width_mm / FT, s, opts)
        self.count += 1
        try:
            ld = tn.AddLeader(DB.TextNoteLeaderTypes.TNLT_STRAIGHT_L)
            ld.End = self.p(end_x, end_y)
        except Exception:
            self.line(end_x, end_y, x - 0.5, end_y)


def draw(doc, view, rows):
    """rows: {"skirting": [(code, style name, desc)], "floors": [(code, fill type id, desc)]}. Returns the
    legend's size (w, h) in paper mm."""
    dw = Drawer(doc, view)
    c0, c1, c2 = COL_MM
    W = c0 + c1 + c2
    y = 0.0
    # device / key symbols: placed first, far to the right, and measured with ONE regenerate (1-2 s each on P5)
    placed, sizes, n_sym = {}, {}, 0
    for key in ("devices", "key"):
        for i, item in enumerate(rows.get(key) or []):
            if item[1] and "draw" not in item[1]:
                el = dw.symbol(item[1], 400.0 + 40.0 * n_sym, 0.0)
                n_sym += 1
                if el is not None:
                    placed[(key, i)] = el
    if placed:
        doc.Regenerate()
        for kk, el in list(placed.items()):
            # user rule 2026-11-06 ("Keep big device symbols"): a device symbol Revit reports as big (P5 D120: a
            # 60 mm box at 1:50, the drawn symbol is small) is kept and centred in its row like the user did
            sizes[kk] = dw.size(el)
    for key, title in SECTIONS:
        items = rows.get(key) or []
        if not items:
            continue
        top = y
        # title row (spans the table)
        dw.text(PAD, y - (TITLE_H - 3.0) / 2.0, title, dw.t_title, W - 2 * PAD)
        y -= TITLE_H
        dw.line(0, y, W, y)
        # header row
        head = SECTION_HEAD.get(key, HEAD)
        dw.text(PAD, y - 1.4, head[0], dw.t_desc, c0 + c1 - 2 * PAD)
        dw.text(c0 + c1 + PAD, y - 1.4, head[1], dw.t_desc, c2 - 2 * PAD)
        y -= HEAD_H
        dw.line(0, y, W, y)
        dw.line(c0 + c1, top - TITLE_H, c0 + c1, y)
        has_code = False
        if key in ("devices", "key"):
            for i, (code, sample, desc) in enumerate(items):
                el = placed.get((key, i))
                w, h, cx0, cy0 = sizes.get((key, i), (0.0, 0.0, 0.0, 0.0))
                shape = (sample or {}).get("draw")
                if shape:
                    tw = 1.6 * len(sample.get("code") or u"") + 1.6       # as the code boxes above
                    # user rule 2026-11-06 ("Square floor diamond"): the floor diamond is 9 x 9 mm whatever the code
                    w, h = (KEY_DIAMOND_MM, KEY_DIAMOND_MM) if shape == "diamond" else (tw + 1.2, 4.6)
                if key == "key":
                    lines = desc.get("lines") or []
                    th = 4.0 * len(lines) + (4.0 if desc.get("note") else 0.0)
                else:
                    th = dw.text(c0 + c1 + PAD, y - PAD, desc or MISSING, dw.t_desc, c2 - 2 * PAD, measure=True)
                # device rows keep the text's height (a device symbol's box can be far bigger than what it draws)
                rh = max(ROW_MIN, th + 2 * PAD) if key == "devices" else max(ROW_MIN, h + 2 * PAD, th + 2 * PAD)
                mid = y - rh / 2.0
                note_h = 0.0
                if key == "key" and desc.get("note"):
                    # room for the note under the symbol and its arrows (A-04.02, 2026-11-06: the 'Lưu ý' line sat
                    # on 'Cao độ bậu cửa ...')
                    note_h = 4.5
                    rh = max(rh, h + 2 * PAD + note_h, 4.4 * len(lines) + 2 * PAD + note_h)
                    mid = y - (rh - note_h) / 2.0
                cx = (c0 + c1) / 2.0
                if el is not None:
                    dw.move_to(el, cx0, cy0, cx, mid)
                if key == "key":
                    if shape == "box":
                        dw.rect(cx - w / 2.0, mid - h / 2.0, cx + w / 2.0, mid + h / 2.0, dw.box)
                        dw.centred_text(cx, mid, sample["code"], dw.t_code)
                    elif shape == "diamond":
                        pts = [(cx - w / 2.0, mid), (cx, mid + h / 2.0), (cx + w / 2.0, mid), (cx, mid - h / 2.0)]
                        for j in range(4):
                            a, b = pts[j], pts[(j + 1) % 4]
                            dw.line(a[0], a[1], b[0], b[1], dw.box)
                        dw.centred_text(cx, mid, sample["code"], dw.t_code)
                    n = len(lines)
                    step = max(h / 4.0, 2.2)
                    ind = (sample or {}).get("ind") or []
                    end_x = cx + w / 2.0 + 0.4
                    if ind:
                        # spot elevation: the type's indicators beside the symbol (as P5's CD.08: 'FFL' / 'SFL'),
                        # the arrows point at them
                        tx0 = cx + w / 2.0 + 1.0
                        for j, s in enumerate(ind):
                            ly = (mid + step if j == 0 else mid - step) if len(ind) == 2 else mid
                            dw.text(tx0, ly + 1.4, s, dw.t_desc, 12.0)
                        end_x = tx0 + 1.6 * max([len(s) for s in ind]) + 1.2
                    for j, s in enumerate(lines):
                        ly = (mid + step if j == 0 else mid - step) if n == 2 else mid
                        dw.pointer(c0 + c1 + PAD, ly + 1.4, s, end_x, ly, c2 - 2 * PAD)
                    if desc.get("note"):
                        dw.text(c0 + c1 + PAD, y - rh + PAD + note_h - 1.0, desc["note"], dw.t_desc, c2 - 2 * PAD)
                y -= rh
                dw.line(0, y, W, y)
            if key == "devices":
                # user rule 2026-11-06 ("Divider in device rows"): KÝ HIỆU | TÊN THIẾT BỊ divided down every row
                dw.line(c0 + c1, top - TITLE_H - HEAD_H, c0 + c1, y)
            dw.line(0, top, W, top)
            dw.line(0, top, 0, y)
            dw.line(W, top, W, y)
            continue
        for code, sample, desc in items:
            h = dw.text(c0 + c1 + PAD, y - PAD, desc or MISSING, dw.t_desc, c2 - 2 * PAD, measure=True)
            rh = max(ROW_MIN, h + 2 * PAD)
            mid = y - rh / 2.0
            if code:
                # code in a small box, as on the P5 legend
                has_code = True
                ch = dw.text(PAD + 0.6, mid + 1.6, code, dw.t_code, c0 - 2 * PAD)
                bw = min(c0 - 2 * PAD, 1.6 * len(code) + 1.6)
                dw.rect(PAD, mid - ch / 2.0 - 0.3, PAD + bw, mid + ch / 2.0 + 0.3, dw.box)
                sx0 = c0 + (c1 - SAMPLE_W) / 2.0
            else:
                # no code (masonry rows): the hatch alone, centred in the 'Kí hiệu' cell, as on the sample
                sx0 = (c0 + c1 - SAMPLE_W) / 2.0
            if key == "skirting":
                st = _line_style(doc, (sample,)) if sample else None
                dw.line(sx0, mid, sx0 + SAMPLE_W, mid, st)
            elif sample is not None:
                dw.fill(sx0, mid - SAMPLE_H / 2.0, sx0 + SAMPLE_W, mid + SAMPLE_H / 2.0, sample)
            else:
                dw.rect(sx0, mid - SAMPLE_H / 2.0, sx0 + SAMPLE_W, mid + SAMPLE_H / 2.0, dw.box)
            y -= rh
            dw.line(0, y, W, y)
        if has_code:
            dw.line(c0, top - TITLE_H - HEAD_H, c0, y)
        # outer border: top + sides (the last row line is the bottom)
        dw.line(0, top, W, top)
        dw.line(0, top, 0, y)
        dw.line(W, top, W, y)
    return W, -y, dw.count


# ---------------------------------------------------------------------------
# 4. one sheet
# ---------------------------------------------------------------------------
def legend_name(sheet):
    """v0.8 (user 2026-11-06: "Ghi chú vlht should be just Ghi chú"): 'GHI CHÚ - <sheet>'. Older names (v0.3-0.7
    'GHI CHÚ VLHT - <sheet>', v0.1-0.2 'GHI CHÚ LÁT SÀN - <sheet>') still count as this tool's legend."""
    return u"GHI CHÚ - %s" % sheet.SheetNumber


def old_legend_names(sheet):
    return [u"GHI CHÚ VLHT - %s" % sheet.SheetNumber, u"GHI CHÚ LÁT SÀN - %s" % sheet.SheetNumber]


UNPLACED_SUFFIX = u" (not on a sheet)"


def on_any_sheet(doc, view):
    """2026-11-17: True when `view` is placed on a sheet."""
    for vp in DB.FilteredElementCollector(doc).OfClass(DB.Viewport):
        try:
            if vp.ViewId == view.Id:
                return True
        except Exception:
            continue
    return False


def set_aside_unplaced(doc, view, notes, sheet_no):
    """2026-11-17: a material legend named for a sheet but placed on none (its sheet was deleted and the number used
    again): renamed '<name> (not on a sheet)' (or '… 2', '… 3') so this sheet gets a fresh one. Never deleted (it
    may hold typed descriptions). Inside the caller's transaction. -> True when renamed."""
    if on_any_sheet(doc, view):
        return False
    base = nfc(view.Name)
    names = set(nfc(v.Name) for v in DB.FilteredElementCollector(doc).OfClass(DB.View) if v.ViewType == DB.ViewType.Legend)
    new = base + UNPLACED_SUFFIX
    k = 2
    while new in names:
        new = u"%s%s %d" % (base, UNPLACED_SUFFIX, k)
        k += 1
    try:
        view.Name = new
    except Exception:
        return False
    notes.append(u"%s: old legend '%s' was not on any sheet; renamed '%s', a new one made." % (sheet_no, base, new))
    return True


def _keyplan_vp(doc, sheet):
    """The keyplan viewport of the sheet: a view named '... VỊ TRÍ' or with scale >= 1:500."""
    best = None
    for vid in sheet.GetAllViewports():
        vp = doc.GetElement(vid)
        v = doc.GetElement(vp.ViewId)
        nm = _plain(v.Name)
        score = 0 if u"vi tri" in nm else (1 if (v.Scale or 0) >= 500 else 9)
        if score < 9 and (best is None or score < best[0]):
            best = (score, vp)
    return best[1] if best else None


def make_legend(doc, sheet, view_ids, notes, lang="en", skirt_view_ids=None, wall_view_ids=None):
    """Build + place the legend of one sheet (inside the caller's transaction). view_ids: the sheet's finish
    views (TƯỜNG XÂY, TRẦN, LÁT SÀN); skirt_view_ids: the lát sàn ones (skirting notes); wall_view_ids: the
    TƯỜNG XÂY ones (every wall shown -> section GHI CHÚ TƯỜNG XÂY). Returns a report."""
    rep = {"sheet": sheet.SheetNumber, "legend": None, "rows": 0, "missing": [], "items": 0}
    name = legend_name(sheet)
    taken = [name] + old_legend_names(sheet)
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        if v.ViewType == DB.ViewType.Legend and nfc(v.Name) in taken:
            # 2026-11-17 (user, G19 ACD.04 re-run: "the sheets don't have the material legend"): a legend of a
            # deleted sheet with the same number is not on any sheet: renamed out of the way (kept), a new one made
            if set_aside_unplaced(doc, v, notes, sheet.SheetNumber):
                continue
            notes.append(u"%s: legend '%s' already exists, not made again." % (sheet.SheetNumber, nfc(v.Name)))
            return rep
    import time
    view, w, h = build_legend(doc, rep, name, view_ids, notes, sheet.SheetNumber, skirt_view_ids, wall_view_ids)
    if view is None:
        return rep
    tim = rep["timing"]
    t3 = time.time()
    # under the keyplan, left edges lined up; when replacing, where the old legend was (2026-11-06, A-04.02: the
    # old legend had been moved off the keyplan, the new one went back under it onto another view)
    kp = _keyplan_vp(doc, sheet)
    old_vp = None
    olds = [n + u" (old)" for n in [name] + old_legend_names(sheet)]
    for vid in sheet.GetAllViewports():
        q = doc.GetElement(vid)
        try:
            if nfc(doc.GetElement(q.ViewId).Name) in olds:
                old_vp = q
        except Exception:
            continue
    ref = old_vp if old_vp is not None else kp
    vp = DB.Viewport.Create(doc, sheet.Id, view.Id, DB.XYZ(0, 0, 0))
    if ref is not None:
        try:
            vp.ChangeTypeId(ref.GetTypeId())
        except Exception:
            pass
    # speed (2026-11-07): ONE regenerate for the new viewport's size (a sheet regenerate took 5-10 s on P5; the
    # move is worked out, not regenerated: the box only shifts)
    doc.Regenerate()
    o = vp.GetBoxOutline()
    c0 = vp.GetBoxCenter()
    bw, bh = o.MaximumPoint.X - o.MinimumPoint.X, o.MaximumPoint.Y - o.MinimumPoint.Y
    if old_vp is not None:
        # same top-left corner as the old legend (A-04.02 2026-11-06: the old one had been moved off the keyplan)
        qo = old_vp.GetBoxOutline()
        cx, cy = qo.MinimumPoint.X + bw / 2.0, qo.MaximumPoint.Y - bh / 2.0
        rep["placed"] = "old"
    elif kp is not None:
        # under the keyplan's box and its title (a title can hang below the box), then the gap
        ko = kp.GetBoxOutline()
        low = ko.MinimumPoint.Y
        try:
            low = min(low, kp.GetLabelOutline().MinimumPoint.Y)
        except Exception:
            pass
        cx, cy = ko.MinimumPoint.X + bw / 2.0, low - GAP_UNDER_KEYPLAN / FT - bh / 2.0
    else:
        cx, cy = c0.X, c0.Y
        notes.append(u"%s: no keyplan found; legend placed at the sheet origin." % sheet.SheetNumber)
    if ref is not None:
        vp.SetBoxCenter(DB.XYZ(cx, cy, 0))
    if ref is not None and old_vp is None:
        # overlap check only for a first placement: Revit's first look at a plan viewport's box costs 5.5-6 s
        # per plan (P5 A.CD.14.03: 30 s for 5 plans, 2026-11-07); a replaced legend goes where the user put the
        # old one, so it is not checked
        dx, dy = cx - c0.X, cy - c0.Y
        x0, y0 = o.MinimumPoint.X + dx, o.MinimumPoint.Y + dy
        x1, y1 = o.MaximumPoint.X + dx, o.MaximumPoint.Y + dy
        skip = [iv(vp.Id)] + ([iv(old_vp.Id)] if old_vp is not None else [])
        for vid in sheet.GetAllViewports():
            other = doc.GetElement(vid)
            if iv(other.Id) in skip:
                continue
            q = other.GetBoxOutline()
            if x0 < q.MaximumPoint.X and q.MinimumPoint.X < x1 and y0 < q.MaximumPoint.Y and q.MinimumPoint.Y < y1:
                notes.append(u"%s: the legend overlaps '%s'; move it by hand." %
                             (sheet.SheetNumber, nfc(doc.GetElement(other.ViewId).Name)))
    tim["place"] = round(time.time() - t3, 1)
    return rep


def build_legend(doc, rep, name, view_ids, notes, label, skirt_view_ids=None, wall_view_ids=None):
    """Read the views, find descriptions and samples, and draw a new legend view `name` (not placed).
    Fills `rep` (rows, missing, walls, codes, no_fill, items, legend, size_mm, timing). Returns (view, w, h);
    view None when there is nothing to list or no legend to copy. Used by one sheet's legend and by the
    overall legend of many sheets (user 2026-11-05: "the overall legend of a bunch of sheets")."""
    import time
    run_reset()                 # each build reads the model afresh, once
    t0 = time.time()
    tim = {}
    rep["timing"] = tim
    got = collect(doc, view_ids, skirt_view_ids=skirt_view_ids)
    walls = wall_hatches(doc, wall_view_ids or [])
    tim["collect"] = round(time.time() - t0, 1)
    if got.get("skirt_placeholders"):
        notes.append(u"%s: %d skirting note(s) still read '%s' (ids %s): listed as '%s' in the legend; give "
                     u"them their code." % (label, len(got["skirt_placeholders"]), MISSING,
                                 u", ".join([str(i) for i in got["skirt_placeholders"]]), MISSING))
    if not (walls or got["walls"] or got["ceilings"] or got["floors"] or got["skirting"]):
        notes.append(u"%s: no wall shown in a TƯỜNG XÂY plan and no finish tag (ceiling, floor) or skirting note "
                     u"on its views, no legend." % label)
        return None, 0, 0
    want = []
    for k in CODE_KINDS:
        for c in got[k]:
            if CODE_RE.match(c.upper()):
                want.append(c)
    for c, _s in got["skirting"]:
        if CODE_RE.match(c.upper()):           # not the '[Chờ bổ sung]' placeholder
            want.append(c)
    t1 = time.time()
    lk = lookup(doc, want, [s for _c, s in got["skirting"]])
    tim["lookup"] = round(time.time() - t1, 1)
    rows = {"wall_types": [], "walls": [], "ceilings": [], "floors": [], "skirting": []}
    t2 = time.time()
    hl = hatch_lookup(doc, [k for k, _g in walls]) if walls else {}
    tim["walls"] = round(time.time() - t2, 1)
    rep["walls"] = []
    for k, g in walls:
        h = hl.get(k) or {}
        rows["wall_types"].append((u"", h.get("fill"), h.get("desc")))
        rep["walls"].append({"hatch": u"%s" % (k[0] or k[1]), "materials": g["materials"], "walls": g["n"],
                             "desc": h.get("desc"), "src": h.get("src")})
        if not h.get("desc"):
            rep["missing"].append(u"walls %s" % u"/".join(g["materials"]))
    by_code = fill_types_by_code(doc)
    rep["no_fill"] = []
    for kind in CODE_KINDS:
        for code in got[kind]:
            hit = lk["codes"].get(code.upper())
            desc = hit["desc"] if hit else got["type_desc"].get(code.upper())
            if not desc:
                rep["missing"].append(code)
            fill = by_code.get(code.upper())
            if fill is None and kind == "ceilings" and code.upper() in got["surface"]:
                # the hatch the ceiling shows in the plan, before any legend row (user 2026-11-05)
                fill = fill_type_by_hatch(doc, got["surface"][code.upper()])
            if fill is None:
                fill = hit["fill"] if hit else None
            if fill is None and kind == "floors":   # wall / ceiling finishes: an empty box, as on the sample
                rep["no_fill"].append(code)
            rows[kind].append((code, fill, desc))
    rep["codes"] = dict((k, list(got[k])) for k in CODE_KINDS)
    for code, style in got["skirting"]:
        if code == MISSING:                    # no code yet: no description either (not guessed from the style)
            rows["skirting"].append((code, style, MISSING))
            continue
        hit = lk["codes"].get(code.upper())
        desc = hit["desc"] if hit else lk["styles"].get(style)
        if not desc:
            rep["missing"].append(code)
        rows["skirting"].append((code, style, desc))
    # ceiling devices shown in the TRẦN plans (the plans that are neither lát sàn nor tường xây)
    t4 = time.time()
    ceil_ids = [i for i in view_ids if i not in (skirt_view_ids or []) and i not in (wall_view_ids or [])]
    devs = devices_shown(doc, ceil_ids)
    dl = device_lookup(doc, [k for k, _g in devs]) if devs else {}
    rows["devices"] = []
    rep["devices"] = []
    for k, g in devs:
        h = dl.get(k) or {}
        rows["devices"].append((u"", h.get("sample"), h.get("desc")))
        rep["devices"].append({"type": u"%s : %s" % k, "n": g["n"], "desc": h.get("desc"), "src": h.get("src"),
                               "symbol": (u"P5 legend" if (h.get("sample") or {}).get("copy") else
                                          (u"loaded family" if h.get("sample") else u"none"))})
        if not h.get("desc"):
            rep["missing"].append(u"%s : %s" % k)
    tim["devices"] = round(time.time() - t4, 1)
    # symbol key: the tag types used on all the finish plans
    items, unknown = key_items(doc, view_ids)
    rows["key"] = []
    rep["key"] = []
    for kind, ttype, info in items:
        if kind[0] == "spot":
            ind = info.get("ind") or []
            lines = [SPOT_MEANING.get(x.upper(), MISSING) for x in ind]
            for x in ind:
                if x.upper() not in SPOT_MEANING:
                    notes.append(u"%s: no meaning known for the spot elevation indicator '%s': '%s' written." %
                                 (label, x, MISSING))
            rows["key"].append((u"", {"tag": ttype, "ind": ind}, {"lines": lines, "note": None}))
            rep["key"].append(u"spot %s" % u"/".join(ind))
            continue
        if kind in KEY_SHAPE:
            # a keynote tag shows nothing in a legend (no element to read; P5 2026-11-06 test: an empty 8.5 mm
            # square): its shape is drawn around the sheet's code, as on the sample sheet and P5's CD.08
            sample = {"draw": KEY_SHAPE[kind], "code": info.get("code") or u"?"}
        else:
            sample = {"tag": ttype}
        rows["key"].append((u"", sample, {"lines": KEY_MEANING[kind], "note": KEY_NOTE.get(kind)}))
        rep["key"].append(u"%s %s" % kind)
    if unknown:
        notes.append(u"%s: no meaning known for %s: not in the symbol key (Cần xác nhận lại)." %
                     (label, u", ".join(unknown)))
    # an empty legend view: a duplicate of an existing legend (the API cannot create a legend)
    src = None
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        if v.ViewType == DB.ViewType.Legend and not v.IsTemplate:
            src = v
            break
    if src is None:
        notes.append(u"No legend view in the model to copy: the API can't make the first one. Make one legend by hand.")
        return None, 0, 0
    view = doc.GetElement(src.Duplicate(DB.ViewDuplicateOption.Duplicate))
    view.Name = name
    view.Scale = SCALE
    t2 = time.time()
    w, h, n = draw(doc, view, rows)
    tim["draw"] = round(time.time() - t2, 1)
    big = []
    for kk in rows.get("_dropped") or []:
        if kk[0] == "devices" and kk[1] < len(rep.get("devices") or []):
            rep["devices"][kk[1]]["symbol"] = u"too big, left out"
            big.append(rep["devices"][kk[1]]["type"])
    if big:
        notes.append(u"%s: the symbol of %s is bigger than a row (%d mm): left out, draw it by hand." %
                     (label, u", ".join(big), int(LC_ROW_MAX_MM)))
    rep["items"] = n
    rep["rows"] = sum(len(r) for r in rows.values())
    rep["legend"] = iv(view.Id)
    rep["size_mm"] = [round(w, 1), round(h, 1)]
    if rep["missing"]:
        notes.append(u"%s: no description in the model's legends for %s: '%s' written." %
                     (label, u", ".join(rep["missing"]), MISSING))
    if rep.get("no_fill"):
        notes.append(u"%s: no fill region type named like %s and no legend row with its fill: empty box drawn." %
                     (label, u", ".join(rep["no_fill"])))
    return view, w, h


# ---------------------------------------------------------------------------
# 5. the overall legend of many sheets (user 2026-11-05: "the overall legend of a bunch of sheets",
#    "Legend view only"): one legend listing what all the sheets use, made in the Project Browser, not placed
# ---------------------------------------------------------------------------
def overall_name(doc, sheet_numbers):
    """'GHI CHÚ - TỔNG HỢP <first> - <last>' (Cần xác nhận lại), ' (2)', ' (3)' ... when taken."""
    nums = sorted(sheet_numbers, key=natural)
    base = u"GHI CHÚ - TỔNG HỢP %s" % (nums[0] if len(nums) == 1 else u"%s - %s" % (nums[0], nums[-1]))
    taken = set()
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        try:
            taken.add(nfc(v.Name))
        except Exception:
            continue
    name, k = base, 2
    while name in taken:
        name = u"%s (%d)" % (base, k)
        k += 1
    return name


def make_overall(doc, sheet_numbers, view_ids, notes, skirt_view_ids=None, wall_view_ids=None):
    """Build the overall legend of the given views (all the chosen sheets' finish plans) in a new legend view,
    not placed on any sheet (inside the caller's transaction). Rows are shared: a code or a wall hatch used on
    several sheets is listed once. Returns a report like make_legend's, with "name" and "sheets"."""
    name = overall_name(doc, sheet_numbers)
    rep = {"sheet": u"", "sheets": list(sheet_numbers), "name": name, "legend": None, "rows": 0, "missing": [],
           "items": 0}
    build_legend(doc, rep, name, view_ids, notes, name, skirt_view_ids, wall_view_ids)
    return rep


def sheet_finish_views(doc, sheet):
    """The sheet's finish plans: (all ids, lát sàn ids, TƯỜNG XÂY ids), read like Auto annotate's `_legends`
    (view or template name, lát sàn first, 'tran' last). Lives here, not in av_auto_annotate.py, because
    another chat was editing that shared file (2026-11-05)."""
    import av_auto_annotate as AA
    ids, sk, wl = [], [], []
    for vid in sheet.GetAllViewports():
        try:
            v = doc.GetElement(doc.GetElement(vid).ViewId)
        except Exception:
            continue
        if not isinstance(v, DB.ViewPlan):
            continue
        for k in AA.KIND_ORDER:       # 2026-11-11: + 'tuong_san' (walls + floors on one plan)
            if AA.view_kind_ok(doc, v, k):
                ids.append(iv(v.Id))
                if k in ("lat_san", "tuong_san"):
                    sk.append(iv(v.Id))
                if k in ("tuong_xay", "tuong_san"):
                    wl.append(iv(v.Id))
                break
    return ids, sk, wl


def legend_overall(doc, sheet_ids):
    """One overall material legend for many sheets, NOT placed (drag it from Project Browser > Legends).
    One TransactionGroup "AV Material legend (overall)" = one Ctrl+Z.
    Returns {"legend": rep or None, "skipped": [...], "notes": [...]}."""
    import av_autodim as AD
    out = {"legend": None, "skipped": [], "notes": []}
    ids, sk, wl, nums = [], [], [], []
    for sid in sheet_ids:
        sheet = doc.GetElement(eid(sid))
        if sheet is None:
            continue
        a, b, c = sheet_finish_views(doc, sheet)
        if not a:
            out["skipped"].append(u"%s: no TƯỜNG XÂY / TRẦN / LÁT SÀN plan on it." % sheet.SheetNumber)
            continue
        nums.append(sheet.SheetNumber)
        for lst, src in ((ids, a), (sk, b), (wl, c)):
            for n in src:
                if n not in lst:
                    lst.append(n)
    if not ids:
        return out
    guard = None
    try:
        guard = AD._guard()
    except Exception:
        guard = None
    tg = DB.TransactionGroup(doc, "AV Material legend (overall)")
    tg.Start()
    try:
        t = DB.Transaction(doc, "Overall material legend")
        if guard is not None:
            fo = t.GetFailureHandlingOptions()
            fo.SetFailuresPreprocessor(guard())
            t.SetFailureHandlingOptions(fo)
        t.Start()
        try:
            r = make_overall(doc, nums, ids, out["notes"], skirt_view_ids=sk, wall_view_ids=wl)
            t.Commit()
        except Exception:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
            raise
        out["legend"] = r
        if r.get("legend"):
            tg.Assimilate()
        else:
            tg.RollBack()
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise
    return out
