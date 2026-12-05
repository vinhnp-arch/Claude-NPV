# -*- coding: utf-8 -*-
"""
Auto annotate - dimensions + tags on the plan views of a sheet (shared logic)
=============================================================================
Version 0.1 (2026-11-03): preset MẶT BẰNG TƯỜNG XÂY; then TRẦN (ceiling plans) and LÁT SÀN (2026-11-04:
floor finish keynote tags + spot elevations, `_tag_floors`).
Used by:
  - agent runs through  revit-tools/17_auto-annotate/01_auto_annotate.py  (CPython 3)
  - the pyRevit button  NPV_Tool > Annotate > Auto annotate  (IronPython 2.7, to come)
so keep it Python 2/3 compatible (no f-strings, no all()/sum() over generators).

MODIFIES THE MODEL: adds dimensions and tags to the chosen plan views, one undo step
("AV Auto annotate"). Never edits or deletes existing elements.

Per view, in this order (tags avoid the new dimensions):
  1. dimensions through AutoDim (lib/av_autodim.py): outer chains ("exterior", + grids) and
     one chain per room and direction ("interior"); rules from the architect's CAN-04
     corrections (ARV_DanTrangCanHo v2), see 17_auto-annotate/README.md
  2. door / window tags: one per opening not tagged yet, host + links, on a free spot beside
     the wall next to the opening (not on walls, tags, text, dimensions; door swings avoided);
     leader only when it doesn't fit there (leader 'auto')
  3. wall tags: one per wall type per room, on its longest wall, label about 9 mm into the
     room with a leader to the wall; walls = finish walls (WF-.. cladding / paint, default,
     like the FPT sample sheet) or masonry walls ("wall_tag_on")
Placement = best_spot from lib/av_room_finish.py (paper mm, hard / soft obstacles).
"""
import math

try:
    from pyrevit.api import DB
except ImportError:
    from pyrevit import DB

import av_autodim as AD
import av_room_finish as RF
import av_finish_legend as FL      # lát sàn material legend (tags kind "legend", 2026-11-05)

FT = 304.8
VERSION = "0.1"

PRESETS = {
    # preset key: words looked for in the view name or its template name (accents / case ignored)
    "tuong_xay": [u"tuong xay", u"tuongxay"],
    "tran": [u"tran"],                       # MẶT BẰNG TRẦN (view or template name, e.g. "... - TRẦN")
    "lat_san": [u"lat san", u"latsan"],      # MẶT BẰNG LÁT SÀN (user 2026-11-04; P5 "... - LÁT SÀN")
    # 2026-11-11 (user, Thang máy): one plan for walls + floors, view suffix "TƯỜNG, SÀN" -> wall AND floor items
    "tuong_san": [u"tuong san"],
}
# order to test a view's kind: combined first, 'tran' last (its word is the loosest match)
KIND_ORDER = ("tuong_san", "lat_san", "tuong_xay", "tran")

DEFAULTS = {
    "preset": "tuong_xay",      # "" = any plan view
    # exterior + interior rooms / spaces + openings in concrete walls + doors no chain locates
    "dims": ["exterior", "interior", "wall_openings", "free_doors"],
    "steps": True,              # stepped outer rows along the inner edges of L-shaped crops
    "spaces": False,            # spaces without a Room get interior chains too (option; +~15 s per
                                # view on P5, found nothing in 3 test views; user 2026-11-04: option, off)
    "grids": True,              # grids in the outer chains
    "sides": ["B", "T", "L", "R"],
    "dim_type": "AV_Dim 2.2mm_Cut dim 4mm",
    "tags": ["doors", "windows", "walls"],
    "wall_tag_on": "room",      # room (one keynote per finish per room, user 2026-11-06) | finish | masonry
    "door_tag_type": "",        # "Family : Type"; "" = best guess (opening H1/H2 tag, AV_, most used)
    "window_tag_type": "",
    "wall_tag_type": "",
    "ceiling_tag_type": "",     # 2-line code + height tag (ceiling plans)
    "floor_tag_type": "",       # floor finish keynote tag (lát sàn plans; tags kind "floors")
    "spot_type": "",            # spot elevation type (lát sàn plans; tags kind "spots")
    "skirt_style": "A-Hidden",  # skirting line style (lát sàn plans; tags kind "skirting")
    "skirt_codes": {u"FT-01": u"BT-01"},   # floor finish code -> skirting code of the note (user 2026-11-05:
                                # "changes per finish"; only FT-01 -> BT-01 is known, from the user's note)
    "skirt_text": u"",          # note text for a floor finish not in skirt_codes; "" = SKIRT_MISSING
    "skirt_note_type": u"AV_Arial_2.2mm_arrow_border",
    "wall_tag_blank": False,    # True = also tag wall types without a Type Mark (blank tag)
    "leader": "auto",           # auto | always | never (door / window tags; wall tags always lead)
    "include_links": True,
    "skip_tagged": True,
    "room_min_visible": 0.9,
    "lang": "en",
}

OPEN_GAP_MM = 1.0            # paper mm: door / window tag clear of the wall face, swing, other tags (ARV TAG_GAP)
OPEN_ZONE_MM = 12.0          # paper mm: how far beside the wall a door tag may sit before it needs a leader
WALL_INTO_MM = 9.0           # paper mm: wall tag this far into the room from the wall (CT5 / room finish v1.7)
WALL_MAX_DIST_MM = 20.0      # paper mm: no free spot this close to the wall -> no tag (listed in the report)
WALL_COVER_MM = 30.0         # a finish (cladding) wall this close to a masonry face covers that face
WALL_COVER_SHARE = 0.5       # ... when it runs along at least this share of the face's visible length
LOMO_DOOR = u"av-tag-window-lomo h2=0"     # ARV: doors use the H2 = 0 variant
LOMO_WIN = u"av-tag-window-lomo"


# ---------------------------------------------------------------------------
# texts (EN / VI)
# ---------------------------------------------------------------------------
TXT = {
    "not_preset": (u"{0}: not a {1} view, skipped.", u"{0}: không phải bản vẽ {1}, bỏ qua."),
    "not_plan": (u"{0}: not a plan view, skipped.", u"{0}: không phải mặt bằng, bỏ qua."),
    "gone": (u"View {0} no longer exists.", u"Bản vẽ {0} không còn tồn tại."),
    "no_views": (u"Choose at least one view.", u"Hãy chọn ít nhất một bản vẽ."),
    "stopped": (u"Stopped by you after {0} of {1} views; everything undone.",
                u"Bạn đã dừng sau {0} / {1} bản vẽ; đã hoàn tác tất cả."),
    "no_type": (u"No {0} tag type in the model: {0} tags skipped.",
                u"Mô hình không có kiểu tag {0}: bỏ qua tag {0}."),
    "type_used": (u"{0} tag: '{1}' not found, used '{2}'.", u"Tag {0}: không thấy '{1}', đã dùng '{2}'."),
    "no_lomo": (u"Opening tag (H1/H2) family 'AV-Tag-Window-Lomo' is not loaded: {0} tags use '{1}'.",
                u"Chưa nạp family tag lỗ mở (H1/H2) 'AV-Tag-Window-Lomo': tag {0} dùng '{1}'."),
    "crowded": (u"{0} {1}: no free spot, left at the element.", u"{0} {1}: không có chỗ trống, để tại đối tượng."),
    "tag_fail": (u"{0} {1}: Revit refused the tag ({2}).", u"{0} {1}: Revit không tạo được tag ({2})."),
    "blank": (u"Wall type '{0}' has no Type Mark: its tag shows no text.",
              u"Loại tường '{0}' chưa có Type Mark: tag không hiện chữ."),
    "wall_far": (u"Wall {0} ({1}): no free spot near it, not tagged.",
                 u"Tường {0} ({1}): không có chỗ trống gần tường, không tag."),
    "no_mark": (u"Walls not tagged, their type has no Type Mark (the tag would be blank): {0}.",
                u"Không tag tường vì loại tường chưa có Type Mark (tag sẽ trống): {0}."),
    "no_key": (u"Walls not tagged, their type has no keynote (the tag would be blank): {0}.",
               u"Không tag tường vì loại tường chưa có keynote (tag sẽ trống): {0}."),
    "no_wall_seed": (u"No wall keynote tag placed by hand to copy (Revit can't set a keynote tag's source): "
                     u"wall tags skipped. Place one wall keynote tag by hand on this level, then run again.",
                     u"Chưa có keynote tag tường đặt tay để sao chép (Revit không cho đặt nguồn keynote): "
                     u"bỏ qua tag tường. Đặt tay một keynote tag tường ở tầng này rồi chạy lại."),
    "dim_fail": (u"Dimensions failed: {0}", u"Lỗi ghi kích thước: {0}"),
    "no_seed": (u"No floor keynote tag placed by hand to copy (Revit can't set a keynote tag's source): "
                u"floor tags use '{0}'.",
                u"Chưa có keynote tag sàn đặt tay để sao chép (Revit không cho đặt nguồn keynote): "
                u"tag sàn dùng '{0}'."),
    "no_seed_skip": (u"No floor keynote tag placed by hand to copy and no floor tag type: floor tags skipped.",
                     u"Chưa có keynote tag sàn đặt tay để sao chép và không có kiểu tag sàn: bỏ qua tag sàn."),
    "no_spot_type": (u"No spot elevation type in the model: spot elevations skipped.",
                     u"Mô hình không có kiểu cao độ: bỏ qua cao độ."),
    "spot_fail": (u"Floor {0}: Revit refused the spot elevation ({1}).",
                  u"Sàn {0}: Revit không tạo được cao độ ({1})."),
    "spot_crowded": (u"Floor {0} ({1}): no free spot for the spot elevation, left out.",
                     u"Sàn {0} ({1}): không có chỗ trống cho cao độ, bỏ qua."),
    "no_skirt_style": (u"Line style '{0}' not found: skirting lines skipped.",
                       u"Không thấy kiểu nét '{0}': bỏ qua nét len chân tường."),
    "skirt_fail": (u"Skirting lines: {0}", u"Nét len chân tường: {0}"),
    "skirt_nocode": (u"No skirting code for floor finish {0}: its note says '{1}' (add it in Skirting codes).",
                     u"Chưa có mã len chân tường cho hoàn thiện sàn {0}: ghi chú để '{1}' (thêm vào Mã len chân tường)."),
    "door": (u"door", u"cửa đi"),
    "floor": (u"floor", u"sàn"),
    "ceiling": (u"ceiling", u"trần"),
    "window": (u"window", u"cửa sổ"),
    "wall": (u"wall", u"tường"),
}


def T(key, lang, *args):
    pair = TXT.get(key, (key, key))
    s = pair[1] if lang == "vi" else pair[0]
    return s.format(*args) if args else s


def fail(msg):
    raise Exception(msg)


def plain(s):
    """No accents, lower case, single spaces ('MẶT BẰNG TƯỜNG XÂY' -> 'mat bang tuong xay')."""
    import unicodedata
    s = unicodedata.normalize("NFD", s or u"").replace(u"đ", u"d").replace(u"Đ", u"D")
    out = []
    for ch in s:
        if unicodedata.combining(ch):
            continue
        out.append(ch.lower() if (ch.isalnum() or ch in u"=-") else u" ")
    return u" ".join(u"".join(out).split())


def iv(element_id):
    try:
        return int(element_id.Value)
    except Exception:
        return int(element_id.IntegerValue)


def type_label(t):
    """'Family : Type'. The type name comes from SYMBOL_NAME_PARAM: in the button's IronPython,
    Element.Name.GetValue inside this function gave '?' for every tag type (2026-11-04)."""
    fam = u""
    try:
        fam = t.FamilyName or u""
    except Exception:
        pass
    nm = u""
    try:
        p = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
        nm = p.AsString() if p is not None else u""
    except Exception:
        pass
    if not nm:
        try:
            nm = DB.Element.Name.GetValue(t)
        except Exception:
            nm = u""
    if fam and nm:
        return u"%s : %s" % (fam, nm)
    return fam or nm or u"?"


# ---------------------------------------------------------------------------
# views
# ---------------------------------------------------------------------------
def view_kind_ok(doc, view, preset):
    """True when the view's name or its template's name has the preset's words.
    preset: a built-in key (PRESETS) or a list of words (the user's own presets, 2026-11-05)."""
    if isinstance(preset, (list, tuple)):
        words = [plain(w) for w in preset if plain(w)]
    else:
        words = PRESETS.get(preset or "", None)
    if not words:
        return True
    names = [view.Name]
    try:
        tid = view.ViewTemplateId
        if tid is not None and iv(tid) > 0:
            names.append(doc.GetElement(tid).Name)
    except Exception:
        pass
    for nm in names:
        p = plain(nm)
        for w in words:
            if w in p:
                return True
    return False


def preset_label(preset):
    return {"tuong_xay": u"TƯỜNG XÂY", "tran": u"TRẦN", "lat_san": u"LÁT SÀN",
            "tuong_san": u"TƯỜNG, SÀN"}.get(preset, preset or u"")


def views_on_sheet(doc, sheet, preset=None, selected_ids=None):
    """Plan views on a sheet (selected viewports, else all), each flagged with the preset match:
    [(view, matches)]."""
    ids, _notes, _used = AD.views_on_sheet(doc, sheet, selected_ids)
    out = []
    for n in ids:
        view = doc.GetElement(AD.eid(n))
        out.append((view, view_kind_ok(doc, view, preset)))
    return out


# ---------------------------------------------------------------------------
# tag types
# ---------------------------------------------------------------------------
TAG_CATS = {
    "doors": DB.BuiltInCategory.OST_DoorTags,
    "windows": DB.BuiltInCategory.OST_WindowTags,
    # wall finish keynote, 'AV_Keynote Tag : Keynote Number - Finishes Wall' (user, P5 HẦM 1 (2) 2026-11-06)
    "walls": DB.BuiltInCategory.OST_KeynoteTags,
    "ceilings": DB.BuiltInCategory.OST_CeilingTags,
    "floors": DB.BuiltInCategory.OST_KeynoteTags,     # floor finish keynote (office lát sàn sheets)
}


_USED = {}                    # tag usage counts, live only inside run_views ("on")


def tag_types(doc, kind):
    """[(type, label, times used)] for 'doors' | 'windows' | 'walls', best first:
    opening H1/H2 tag (doors / windows), then AV_ / AV- names, then most used."""
    # the usage count is read once per run (run_views clears _USED): 0.4 s per call on P5.
    # Tags placed during the run only add to the type already chosen, so picks don't change.
    used = _USED.get("n") if _USED.get("on") else None
    if used is None:
        used = {}
        for t in DB.FilteredElementCollector(doc).OfClass(DB.IndependentTag):
            try:
                k = iv(t.GetTypeId())
                used[k] = used.get(k, 0) + 1
            except Exception:
                continue
        if _USED.get("on"):
            _USED["n"] = used
    rows = []
    for t in DB.FilteredElementCollector(doc).OfCategory(TAG_CATS[kind]).WhereElementIsElementType():
        lab = type_label(t)
        fam = plain(t.FamilyName)
        rank = 3
        if kind == "doors" and fam == LOMO_DOOR:
            rank = 0
        elif kind in ("doors", "windows") and fam == LOMO_WIN:
            rank = 1
        elif kind == "walls" and u"wall" in plain(lab):
            # P5 'AV_Keynote Tag : Keynote Number - Finishes Wall' (keynote tags: the Floor type is
            # for floors, user 2026-11-06)
            rank = 0
        elif kind == "walls" and u"wall tag" in fam:
            # a type named 'Wall Tag' (G19 'AV_Wall Tag : 8mm') shows the Type Mark; G19's most
            # used AV-Tag-VK-H1 shows nothing on a finish wall (room finish v1.7, ACD.04.01 run 3)
            rank = 1
        elif kind == "ceilings" and (u"height" in fam or fam.endswith(u" h") or fam.endswith(u"_h")
                                     or u"_h " in fam or plain(lab).endswith(u" h")):
            # 2-line ceiling tag: code + height (user 2026-11-04; ARV/FPT 'M_Ceiling Tag w Height H',
            # P5 'Tag Tran_H')
            rank = 0
        elif kind == "floors" and u"floor" in plain(lab):
            # P5 lát sàn sheets: 'AV_Keynote Tag : Keynote Number - Finishes Floor' (FT-01C, FS-02)
            rank = 0
        elif fam.startswith(u"av"):
            rank = 2
        rows.append((rank, -used.get(iv(t.Id), 0), lab, t))
    rows.sort(key=lambda r: (r[0], r[1], r[2]))
    return [(r[3], r[2], -r[1]) for r in rows]


def pick_tag_type(doc, kind, wanted, notes, lang):
    rows = tag_types(doc, kind)
    if not rows:
        notes.append(T("no_type", lang, T(kind[:-1], lang)))
        return None
    if wanted:
        for t, lab, _n in rows:
            if lab == wanted or plain(lab) == plain(wanted):
                return t
        notes.append(T("type_used", lang, T(kind[:-1], lang), wanted, rows[0][1]))
    if kind in ("doors", "windows") and plain(rows[0][0].FamilyName) not in (LOMO_DOOR, LOMO_WIN):
        notes.append(T("no_lomo", lang, T(kind[:-1], lang), rows[0][1]))
    return rows[0][0]


# ---------------------------------------------------------------------------
# what is already tagged
# ---------------------------------------------------------------------------
def tagged_keys(doc, view):
    keys = set()
    for t in AD.owned_by_view(doc, view, DB.IndependentTag):
        try:
            for le in t.GetTaggedElementIds():
                li = le.LinkInstanceId
                if li is not None and iv(li) > 0:
                    keys.add("L%d:%d" % (iv(li), iv(le.LinkedElementId)))
                else:
                    keys.add("H%d" % iv(le.HostElementId))
        except Exception:
            try:
                for i in t.GetTaggedLocalElementIds():
                    keys.add("H%d" % iv(i))
            except Exception:
                continue
    return keys


def elem_key(src, el):
    if src.link is None:
        return "H%d" % iv(el.Id)
    return "L%d:%d" % (iv(src.link.Id), iv(el.Id))


# ---------------------------------------------------------------------------
# placement
# ---------------------------------------------------------------------------
class Placer(RF.LabelPlacer):
    """LabelPlacer of Hoàn thiện phòng (annotations + dimensions = hard, doors / furniture /
    columns = soft) + the walls of the view as hard boxes (a tag never sits on a wall)."""

    def __init__(self, doc, view, cfg, walls, openings=None, srcs=None):
        RF.LabelPlacer.__init__(self, doc, view, [], cfg)
        self.wall_boxes = []
        for w in walls:
            pts = [self.uv(p.X, p.Y) for p in w.corners()]
            self.wall_boxes.append((min([p[0] for p in pts]), min([p[1] for p in pts]),
                                    max([p[0] for p in pts]), max([p[1] for p in pts])))
        self.hard.extend(self.wall_boxes)
        # door / window boxes (frame + swing) are off-limits for tags too (ARV place_opening_tags;
        # G19 ACD.04.01 first run: door tags sat on the swings when these were only 'avoid')
        self.opening_boxes = []
        for src, fi in openings or []:
            try:
                bb = fi.get_BoundingBox(view) if src.link is None else fi.get_BoundingBox(None)
                if bb is None:
                    continue
                pts = []
                for x in (bb.Min.X, bb.Max.X):
                    for y in (bb.Min.Y, bb.Max.Y):
                        q = src.tr.OfPoint(DB.XYZ(x, y, bb.Min.Z))
                        pts.append(self.uv(q.X, q.Y))
                self.opening_boxes.append((min([p[0] for p in pts]), min([p[1] for p in pts]),
                                           max([p[0] for p in pts]), max([p[1] for p in pts])))
            except Exception:
                continue
        self.hard.extend(self.opening_boxes)
        self._drafting(doc, view)
        self._link_lines(view, srcs or [])

    def _drafting(self, doc, view):
        """Detail lines and small detail items drawn in the view are off-limits too (user, P5
        ACD.04.08: a door tag sat on the detail-line cross of a shaft; "don't let annotations
        interfere with the drawing"). A line is cut into short pieces, so a long diagonal does not
        block its whole box."""
        vid = iv(view.Id)
        step = DRAFT_PIECE_MM
        for e in AD.owned_by_view(doc, view):   # no visibility pass in a run (speed)
            try:
                if iv(e.OwnerViewId) != vid:
                    continue
                if isinstance(e, DB.CurveElement):
                    c = e.GeometryCurve
                    if c is None:
                        continue
                    L = c.Length / self.s                    # paper mm
                    n = max(1, int(L / step))
                    for k in range(n + 1):
                        q = c.Evaluate(float(k) / n, True)
                        u = self.uv(q.X, q.Y)
                        self.hard.append((u[0] - step / 2.0, u[1] - step / 2.0, u[0] + step / 2.0, u[1] + step / 2.0))
                elif e.Category is not None and iv(e.Category.Id) == int(DB.BuiltInCategory.OST_DetailComponents)                         and isinstance(e, DB.FamilyInstance):
                    bb = e.get_BoundingBox(view)
                    if bb is None:
                        continue
                    b = self.box(bb)
                    if b[2] - b[0] <= DRAFT_ITEM_MAX_MM and b[3] - b[1] <= DRAFT_ITEM_MAX_MM:
                        self.hard.append(b)
            except Exception:
                continue

    def _line_pieces(self, c):
        step = DRAFT_PIECE_MM
        L = c.Length / self.s
        n = max(1, int(L / step))
        for k in range(n + 1):
            q = c.Evaluate(float(k) / n, True)
            u = self.uv(q.X, q.Y)
            self.hard.append((u[0] - step / 2.0, u[1] - step / 2.0, u[0] + step / 2.0, u[1] + step / 2.0))

    def _link_lines(self, view, srcs):
        """Model / detail lines of the linked models on this floor, inside the crop (P5 ACD.04.08: the shaft
        cross the door tag sat on is model lines in the architecture link)."""
        for src in srcs:
            if src.link is None:
                continue
            try:
                els = list(src.collector(view).OfClass(DB.CurveElement))
            except Exception:
                continue
            for e in els:
                try:
                    if not isinstance(e, DB.ModelCurve):
                        continue                  # a link's detail lines: not counted (P5 ACD.04.08: the
                                                  # L4-L18 link's detail lines sit under door tags the
                                                  # user kept, so they don't show in the view)
                    c = e.GeometryCurve.CreateTransformed(src.tr)
                    if not AD.on_floor(view, c.GetEndPoint(0).Z):
                        continue
                    if not (self.crop_xy(c.GetEndPoint(0).X, c.GetEndPoint(0).Y) or
                            self.crop_xy(c.GetEndPoint(1).X, c.GetEndPoint(1).Y)):
                        continue
                    self._line_pieces(c)
                except Exception:
                    continue

    def free_at(self, c, w, h, ignore):
        """A w x h box centred on c (paper) touches no hard box except those in `ignore`, and lies
        in the crop."""
        b = (c[0] - w / 2.0, c[1] - h / 2.0, c[0] + w / 2.0, c[1] + h / 2.0)
        for o in self.hard:
            if o in ignore:
                continue
            if b[0] < o[2] and o[0] < b[2] and b[1] < o[3] and o[1] < b[3]:
                return False
        for x, y in ((b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])):
            if not self.in_crop(x, y):
                return False
        return True

    def put_at(self, tag, key, c):
        w, h, dx, dy = self.size(tag, key)
        z = tag.TagHeadPosition.Z
        hx, hy = self.xy(c[0] - dx, c[1] - dy)
        tag.TagHeadPosition = DB.XYZ(hx, hy, z)
        self.hard.append((c[0] - w / 2.0, c[1] - h / 2.0, c[0] + w / 2.0, c[1] + h / 2.0))

    def put(self, tag, ref, key, zone, target, end, mode, attached, max_dist=None):
        """Move the tag to the best free spot of `zone` (paper polygon), else just outside it
        with a leader (mode). Returns 'inside' | 'outside' | 'crowded' | 'far' (only spot is
        more than max_dist paper mm from the target: the caller drops the tag)."""
        w, h, dx, dy = self.size(tag, key)
        spot = RF.best_spot(w, h, [zone], target, self.hard, self.soft, [], self.in_crop, mode, end)
        if spot is not None and max_dist is not None and \
                math.hypot(spot["c"][0] - target[0], spot["c"][1] - target[1]) > max_dist:
            return "far"
        z = tag.TagHeadPosition.Z
        if spot is None:
            how, leader, c = "crowded", False, (end[0] + dx, end[1] + dy)
        else:
            c, leader = spot["c"], spot["leader"]
            how = "inside" if spot["inside"] else "outside"
        hx, hy = self.xy(c[0] - dx, c[1] - dy)
        tag.TagHeadPosition = DB.XYZ(hx, hy, z)
        if leader:
            tag.HasLeader = True
            if attached:
                try:
                    tag.LeaderEndCondition = DB.LeaderEndCondition.Attached
                except Exception:
                    pass
            else:
                ex, ey = self.xy(end[0], end[1])
                try:
                    tag.LeaderEndCondition = DB.LeaderEndCondition.Free
                    tag.SetLeaderEnd(ref, DB.XYZ(ex, ey, z))
                except Exception:
                    pass
        self.hard.append((c[0] - w / 2.0, c[1] - h / 2.0, c[0] + w / 2.0, c[1] + h / 2.0))
        return how

    def rect(self, c, d, half_along, half_across):
        """Paper polygon: rectangle centred on c (paper), long side along unit d (paper)."""
        n = (-d[1], d[0])
        out = []
        for sa, sn in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            out.append((c[0] + d[0] * half_along * sa + n[0] * half_across * sn,
                        c[1] + d[1] * half_along * sa + n[1] * half_across * sn))
        return out


# ---------------------------------------------------------------------------
# one view
# ---------------------------------------------------------------------------
def _all_walls(doc, view, srcs, crop, z):
    """Straight basic walls of the view, host + links, finish walls INCLUDED: [(WallInfo, finish?)]."""
    out = []
    for src in srcs:
        col = src.collector(view)
        for w in col.OfClass(DB.Wall):
            try:
                if not isinstance(w.Location, DB.LocationCurve) or not isinstance(w.Location.Curve, DB.Line):
                    continue
                if w.WallType.Kind != DB.WallKind.Basic:
                    continue
                if src.link is not None and not AD.link_elem_in_view(src, w, z, crop):
                    continue
                wi = AD.WallInfo(doc, src, w)
                if wi.ok:
                    out.append((wi, AD.is_finish_wall(w)))
            except Exception:
                continue
    return out


def _new_tag(doc, view, ttype, ref, p):
    return DB.IndependentTag.Create(doc, ttype.Id, view.Id, ref, False, DB.TagOrientation.Horizontal, p)


def _tag_openings(doc, view, cfg, srcs, crop, z, walls, placer, ttypes, done, rep, lang):
    mode = RF.leader_mode(cfg.get("leader"))
    by_key = dict((AD.wall_key(w), w) for w, _f in walls)
    kinds = []
    if "doors" in cfg["tags"] and ttypes.get("doors") is not None:
        kinds.append(("doors", DB.BuiltInCategory.OST_Doors))
    if "windows" in cfg["tags"] and ttypes.get("windows") is not None:
        kinds.append(("windows", DB.BuiltInCategory.OST_Windows))
    zone_mm = OPEN_ZONE_MM
    for kind, bic in kinds:
        ttype = ttypes[kind]
        for src in srcs:
            col = src.collector(view)
            for fi in list(col.OfCategory(bic).WhereElementIsNotElementType()):
                try:
                    if src.link is not None and not AD.link_elem_in_view(src, fi, z, crop):
                        continue
                    key = elem_key(src, fi)
                    if key in done:
                        continue
                    p = src.pt(fi.Location.Point)
                    if not placer.crop_xy(p.X, p.Y):
                        continue
                    host = getattr(fi, "Host", None)
                    wi = by_key.get((src.name, host.Id.ToString())) if host is not None else None
                    d = src.vec(fi.HandOrientation) if wi is None else wi.dir
                    if d is None:
                        continue
                    width = wi.width if wi is not None else 0.6
                    ref = src.ref(DB.Reference(fi))
                    tag = _new_tag(doc, view, ttype, ref, DB.XYZ(p.X, p.Y, view.GenLevel.Elevation if view.GenLevel else 0))
                except Exception as e:
                    rep["notes"].append(T("tag_fail", lang, T(kind[:-1], lang), fi.Id.ToString(),
                                          (u"%s" % e).split("\n")[0][:80]))
                    continue
                c = placer.uv(p.X, p.Y)
                dd = placer.uv(d.X, d.Y)
                ln = math.hypot(dd[0], dd[1]) or 1.0
                dd = (dd[0] / ln, dd[1] / ln)
                tw, th, _dx, _dy = placer.size(tag, iv(ttype.Id))
                # beside the wall, on either side, about the opening's length along it
                half_wall = width / 2.0 / placer.s
                zone = placer.rect(c, dd, max(tw, 6.0) + zone_mm / 2.0,
                                   half_wall + OPEN_GAP_MM + max(tw, th) + zone_mm / 2.0)
                # beside the door only where no drawing object is (detail lines count now); a door tag
                # with nowhere free beside the wall goes IN the opening, on the wall line (user, P5
                # ACD.04.08: the two DS1 tags moved from beside the doors onto the wall line)
                spot = None
                if kind == "doors" and wi is not None:
                    w0 = wi.mid
                    nn = AD.perp(wi.dir)
                    q = p - nn.Multiply(AD.dot(p - w0, nn))      # door point on the wall's centre line
                    spot = placer.uv(q.X, q.Y)
                    tw2, th2, _a, _b = placer.size(tag, iv(ttype.Id))
                    ign = set(placer.wall_boxes)
                    for ob in placer.opening_boxes:
                        if ob[0] - 0.1 <= spot[0] <= ob[2] + 0.1 and ob[1] - 0.1 <= spot[1] <= ob[3] + 0.1:
                            ign.add(ob)
                    if not placer.free_at(spot, tw2, th2, ign):
                        spot = None
                w_, h_, _a, _b = placer.size(tag, iv(ttype.Id))
                beside = RF.best_spot(w_, h_, [zone], c, placer.hard, placer.soft, [], placer.in_crop, mode, c)
                if beside is None and spot is not None:
                    placer.put_at(tag, iv(ttype.Id), spot)
                    how = "inside"
                else:
                    how = placer.put(tag, ref, iv(ttype.Id), zone, c, c, mode, True)
                done.add(key)
                rep["tags"] += 1
                if how == "crowded":
                    rep["notes"].append(T("crowded", lang, T(kind[:-1], lang), fi.Id.ToString()))


def _room_of(rooms, pt):
    """The SMALLEST room containing pt: the P5 basement car-park room's outline (outer loop only)
    holds the whole core, so the first match was the car park instead of the lobby."""
    best = None
    for i, (poly, _n, _num, _r) in enumerate(rooms):
        if AD._pip(pt, poly):
            ar = abs(AD._poly_area(poly))
            if best is None or ar < best[0]:
                best = (ar, i)
    return best[1] if best else None


def _wtype_name(wi):
    """Wall type name; WallType.Name raises 'Name' under IronPython (the button's engine)."""
    try:
        return wi.wall.WallType.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString() or u"?"
    except Exception:
        return u"?"


def _wall_key(wi):
    """The wall type's keynote (P5: WA_M15-TCS180-M15 'WF-01', cladding 'WF-03A'), '' when none."""
    try:
        p = wi.wall.WallType.get_Parameter(DB.BuiltInParameter.KEYNOTE_PARAM)
        return (p.AsString() or u"").strip() if p is not None else u""
    except Exception:
        return u""


def _copy_tags(doc, view, seed, n):
    """n copies of the keynote seed in this view. One CopyElements call costs ~7 s on a view Revit
    hasn't drawn yet whether it copies 1 or 4 tags (P5 TM1 HẦM 1, 2026-11-07), and a call can't copy
    the same element twice: the first call copies the seed, the next ones copy the copies (1, 2, 4 ...)."""
    from System.Collections.Generic import List
    out = []
    srcs, sv = [seed], doc.GetElement(seed.OwnerViewId)
    while len(out) < n:
        ids = List[DB.ElementId]()
        for e in srcs[:n - len(out)]:
            ids.Add(e.Id)
        new = []
        for i in DB.ElementTransformUtils.CopyElements(sv, ids, view, DB.Transform.Identity, DB.CopyPasteOptions()):
            e = doc.GetElement(i)
            if isinstance(e, DB.IndependentTag):
                new.append(e)
        if not new:
            break
        out.extend(new)
        srcs, sv = list(out), view
    return out


def _retarget(tag, ref):
    """Point a keynote tag at ref only (as RF._new_keynote does after its copy)."""
    from System.Collections.Generic import List
    target = ref.ElementId
    tlink = RF._linked_id(ref)
    old = List[DB.Reference]()
    same = False
    for r in tag.GetTaggedReferences():
        if r.ElementId == target and RF._linked_id(r) == tlink:
            same = True
        else:
            old.Add(r)
    if not same:
        add = List[DB.Reference]()
        add.Add(ref)
        tag.AddReferences(add)
    if old.Count:
        tag.RemoveReferences(old)


def _size(placer, tag, key):
    """placer.size, shared by every view of one run: a label of one type and text has the same paper
    size in every view, and reading it costs ~6 s on a view Revit hasn't drawn yet."""
    sizes = _USED.setdefault("sizes", {}) if _USED.get("on") else {}
    if key in sizes and key not in placer.sizes:
        placer.sizes[key] = sizes[key]
    out = placer.size(tag, key)
    sizes[key] = out
    return out


def _tag_walls_room(doc, view, cfg, srcs, walls, placer, ttype, done, rep, lang):
    """Wall finish keynotes, user's rule (P5 LÕI THANG 1 HẦM 1 (2), 2026-11-06): ONE tag per finish
    per room, on one of the room's walls, label inside the room as near the wall as fits, straight
    leader to the wall face. A masonry face covered by a finish wall (cladding) shows the cladding's
    keynote (P. rác: WF-03A); otherwise the masonry type's (WF-01). A type without keynote (concrete
    WS_C300) gets nothing. Keynote tags are copies of a hand-placed one (Revit can't set Key Source)."""
    rooms = AD._room_polys(doc, view, srcs, {"room_ids": None, "_selection": []})
    r_, u_ = AD.unit(view.RightDirection), AD.unit(view.UpDirection)
    min_vis = float(cfg.get("room_min_visible") or 0.9)
    ok_room = []
    for poly, name, num, _r in rooms:
        share = AD._visible_share(poly, view, r_, u_)
        if _is_common(name, num):
            ok_room.append(share * abs(AD._poly_area(poly)) * 0.092903 >= CEIL_MIN_SHOWN_M2_ROOM)
        else:
            ok_room.append(share >= min_vis)
    finishes = [wi for wi, fin in walls if fin]
    cover = WALL_COVER_MM / FT

    def seen_part(wi):
        seen = []
        for i in range(21):
            p = wi.p0 + (wi.p1 - wi.p0).Multiply(i / 20.0)
            if placer.crop_xy(p.X, p.Y):
                seen.append(p)
        return seen

    def covered(wi, sgn, seen):
        """A finish wall runs along this face of masonry wall wi (side sgn)."""
        a = wi.dir
        n = wi.orient
        face = AD.dot(wi.mid, n) + sgn * wi.width / 2.0
        s0, s1 = sorted([AD.dot(seen[0], a), AD.dot(seen[-1], a)])
        if s1 - s0 <= 0:
            return False
        for f in finishes:
            if not AD.parallel(f.dir, a):
                continue
            if abs(AD.dot(f.mid, n) - face) > f.width / 2.0 + cover:
                continue
            f0, f1 = sorted([AD.dot(f.p0, a), AD.dot(f.p1, a)])
            if (min(s1, f1) - max(s0, f0)) >= WALL_COVER_SHARE * (s1 - s0):
                return True
        return False

    groups = {}            # (room index, keynote) -> [(length, WallInfo, room point, face point)]
    no_key = []
    for wi, finish in walls:
        seen = seen_part(wi)
        if len(seen) < 2:
            continue
        mid = (seen[0] + seen[-1]).Multiply(0.5)
        L = (seen[-1] - seen[0]).GetLength()
        code = _wall_key(wi)
        for sgn in (1.0, -1.0):
            q = mid + wi.orient.Multiply(sgn * (wi.width / 2.0 + 100.0 / FT))
            ri = _room_of(rooms, q)
            if ri is None or not ok_room[ri]:
                continue
            if not finish and covered(wi, sgn, seen):
                continue                       # the cladding on this face is the finish shown
            if not code:
                nm = _wtype_name(wi)
                if nm not in no_key:
                    no_key.append(nm)
                continue
            face = mid + wi.orient.Multiply(sgn * wi.width / 2.0)
            off = wi.orient.Multiply(sgn * wi.width / 2.0)
            groups.setdefault((ri, code), []).append((L, wi, q, face, (seen[0] + off, seen[-1] + off)))
            if finish:
                break                          # a cladding faces one room only
    # a finish already tagged in that room (by hand or an earlier run) is not tagged again
    have = set()
    for t in AD.owned_by_view(doc, view, DB.IndependentTag):
        try:
            if t.Category is None or iv(t.Category.Id) != int(DB.BuiltInCategory.OST_KeynoteTags):
                continue
            ri = _room_of(rooms, t.TagHeadPosition)
            if ri is not None:
                have.add((ri, (t.TagText or u"").strip()))
        except Exception:
            continue
    if no_key:
        rep["notes"].append(T("no_key", lang, u", ".join(no_key)))
    todo = [k for k in sorted(groups.keys()) if k not in have]
    if not todo:
        return
    keys = set()
    for wi, _f in walls:
        keys.add(elem_key(wi.src, wi.wall))
    seed = _floor_seed(doc, view, keys, u"wall")
    if seed is None:
        rep["notes"].append(T("no_wall_seed", lang))
        return
    lvz = view.GenLevel.Elevation if view.GenLevel else 0

    def geom(c):
        """(end, target, wall direction, extent) in paper mm for candidate c."""
        _L, wi, q, face, ext = c
        end = placer.uv(face.X, face.Y)
        into = placer.uv(q.X, q.Y)
        ln = math.hypot(into[0] - end[0], into[1] - end[1]) or 1.0
        target = (end[0] + (into[0] - end[0]) / ln * WALL_INTO_MM, end[1] + (into[1] - end[1]) / ln * WALL_INTO_MM)
        e0, e1 = placer.uv(ext[0].X, ext[0].Y), placer.uv(ext[1].X, ext[1].Y)
        dl = math.hypot(e1[0] - e0[0], e1[1] - e0[1]) or 1.0
        d = ((e1[0] - e0[0]) / dl, (e1[1] - e0[1]) / dl)
        return end, target, d, (e0, dl)

    def foot(c_pt, g):
        """Point of the wall face square to c_pt, kept on the visible part (paper)."""
        _end, _t, d, (e0, dl) = g
        s = (c_pt[0] - e0[0]) * d[0] + (c_pt[1] - e0[1]) * d[1]
        s = min(max(s, 0.0), dl)
        return (e0[0] + d[0] * s, e0[1] + d[1] * s)

    def point(tag, c):
        """Set a copied tag up for candidate c as RF._new_label does: tag c's wall, label type,
        horizontal, no leader, head on the wall face."""
        _L, wi, q, face, ext = c
        ref = wi.src.ref(DB.Reference(wi.wall))
        _retarget(tag, ref)
        if tag.GetTypeId() != ttype.Id:
            tag.ChangeTypeId(ttype.Id)
        tag.TagOrientation = DB.TagOrientation.Horizontal
        tag.HasLeader = False
        tag.TagHeadPosition = DB.XYZ(face.X, face.Y, lvz)
        return ref

    def fail(c, e):
        rep["notes"].append(T("tag_fail", lang, T("wall", lang), c[1].wall.Id.ToString(),
                              (u"%s" % e).split("\n")[0][:80]))

    # Speed (2026-11-07): on a view Revit hasn't drawn yet, each copy call costs ~7 s whatever it
    # copies and the first box read after a change ~6 s, then the other fresh boxes are free. So all
    # the view's wall tags are copied up front (1, 2, 4 ... per call), set up, and measured together;
    # a nearer piece re-points the same tag instead of deleting it and copying again.
    jobs = []
    for k in todo:
        cands = sorted(groups[k], key=lambda c: -c[0])
        free = [c for c in cands if elem_key(c[1].src, c[1].wall) not in done] or cands[:1]
        jobs.append([k, free, free[0], None, None])
    try:
        made = _copy_tags(doc, view, seed, len(jobs))
    except Exception:
        made = []
    for i, job in enumerate(jobs):
        try:
            if i < len(made):
                job[3] = made[i]
                job[4] = point(made[i], job[2])
            else:                      # copying stopped short: one at a time, as before
                job[4] = job[2][1].src.ref(DB.Reference(job[2][1].wall))
                job[3] = RF._new_label(doc, view, job[2][1].wall, ttype, job[2][3].X, job[2][3].Y, lvz,
                                       seed=seed, ref=job[4])
        except Exception as e:
            if job[3] is not None:
                try:
                    doc.Delete(job[3].Id)  # made a moment ago in this run
                except Exception:
                    pass
            job[3] = None
            fail(job[2], e)
    doc.Regenerate()                   # a copied tag keeps the seed's box until Revit regenerates
    for k, free, pick, tag, ref in jobs:
        if tag is not None:
            _size(placer, tag, u"wk:%d:%s" % (iv(ttype.Id), k[1]))   # all boxes in one refresh

    for k, free, pick, tag, ref in jobs:
        if tag is None:
            continue
        poly = rooms[k[0]][0]
        zone = [placer.uv(p.X, p.Y) for p in poly]
        skey = u"wk:%d:%s" % (iv(ttype.Id), k[1])
        # the piece the label can sit nearest to wins (user's P. rác WF-03A: the short top cladding,
        # leader 7 mm, not the longer lower one 20 mm away)
        if len(free) > 1:
            w, h, _dx, _dy = _size(placer, tag, skey)
            best = None
            for c in free[:6]:
                g = geom(c)
                sp = RF.best_spot(w, h, [zone], g[1], placer.hard, placer.soft, [], placer.in_crop, "always", g[0])
                if sp is None:
                    continue
                f = foot(sp["c"], g)
                dist = math.hypot(sp["c"][0] - f[0], sp["c"][1] - f[1])
                if best is None or dist < best[0] - 1e-6:
                    best = (dist, c)
            if best is not None and best[1] is not pick:
                try:
                    pick = best[1]
                    ref = point(tag, pick)
                    doc.Regenerate()
                except Exception as e:
                    try:
                        doc.Delete(tag.Id)     # made a moment ago in this run
                    except Exception:
                        pass
                    fail(pick, e)
                    continue
        wi = pick[1]
        g = geom(pick)
        how = placer.put(tag, ref, skey, zone, g[1], g[0], "always", False, WALL_MAX_DIST_MM)
        if how in ("far", "crowded"):
            try:
                doc.Delete(tag.Id)             # made a moment ago in this run; nothing of the user's
            except Exception:
                pass
            rep["notes"].append(T("wall_far", lang, wi.wall.Id.ToString(), _wtype_name(wi)))
            continue
        # straight leader: its end square to the label on the wall face (user's tags all are)
        try:
            b = placer.hard[-1]                # the box put() just took
            c_pt = ((b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0)
            f = foot(c_pt, g)
            fx, fy = placer.xy(f[0], f[1])
            if tag.HasLeader:
                tag.LeaderEndCondition = DB.LeaderEndCondition.Free
                tag.SetLeaderEnd(ref, DB.XYZ(fx, fy, tag.TagHeadPosition.Z))
        except Exception:
            pass
        done.add(elem_key(wi.src, wi.wall))
        rep["tags"] += 1


def _tag_walls(doc, view, cfg, srcs, walls, placer, ttype, done, rep, lang):
    if (cfg.get("wall_tag_on") or "room") == "room":
        return _tag_walls_room(doc, view, cfg, srcs, walls, placer, ttype, done, rep, lang)
    on_finish = (cfg.get("wall_tag_on") or "finish") == "finish"
    rcfg = {"room_ids": None, "_selection": []}
    rooms = AD._room_polys(doc, view, srcs, rcfg)
    r_, u_ = AD.unit(view.RightDirection), AD.unit(view.UpDirection)
    min_vis = float(cfg.get("room_min_visible") or 0.9)
    vis = [AD._visible_share(poly, view, r_, u_) >= min_vis for poly, _a, _b, _c in rooms]
    groups = {}            # (room index, wall type id) -> [(length, WallInfo, room side point)]
    for wi, finish in walls:
        if finish != on_finish:
            continue
        # only the part of the wall inside the crop counts (a wall running out of the view got
        # its tag far outside on ACD.04.01, run 2)
        seen = []
        for i in range(21):
            p = wi.p0 + (wi.p1 - wi.p0).Multiply(i / 20.0)
            if placer.crop_xy(p.X, p.Y):
                seen.append(p)
        if len(seen) < 2:
            continue
        mid = (seen[0] + seen[-1]).Multiply(0.5)
        L = (seen[-1] - seen[0]).GetLength()
        for sgn in (1.0, -1.0):
            q = mid + wi.orient.Multiply(sgn * (wi.width / 2.0 + 100.0 / FT))
            ri = _room_of(rooms, q)
            if ri is None or not vis[ri]:
                continue
            k = (ri, iv(wi.wall.GetTypeId()), wi.src.name)
            groups.setdefault(k, []).append((L, wi, q, mid))
            if on_finish:
                break
    def mark_of(wi):
        try:
            mk = wi.wall.WallType.get_Parameter(DB.BuiltInParameter.ALL_MODEL_TYPE_MARK)
            return (mk.AsString() or u"").strip() if mk is not None else u""
        except Exception:
            return u""
    blank = set()
    no_mark = []
    for k in sorted(groups.keys()):
        if not cfg.get("wall_tag_blank", False) and not mark_of(groups[k][0][1]):
            nm = groups[k][0][1].wall.WallType.Name
            if nm not in no_mark:
                no_mark.append(nm)
            continue
        cands = sorted(groups[k], key=lambda c: -c[0])
        pick = None
        for L, wi, q, mid in cands:
            if elem_key(wi.src, wi.wall) not in done:
                pick = (wi, q, mid)
                break
        if pick is None:
            continue
        wi, q, m = pick
        poly = rooms[k[0]][0]
        try:
            ref = wi.src.ref(DB.Reference(wi.wall))
            tag = _new_tag(doc, view, ttype, ref, DB.XYZ(m.X, m.Y, view.GenLevel.Elevation if view.GenLevel else 0))
        except Exception as e:
            rep["notes"].append(T("tag_fail", lang, T("wall", lang), wi.wall.Id.ToString(),
                                  (u"%s" % e).split("\n")[0][:80]))
            continue
        end = placer.uv(m.X, m.Y)
        into = placer.uv(q.X, q.Y)
        ln = math.hypot(into[0] - end[0], into[1] - end[1]) or 1.0
        target = (end[0] + (into[0] - end[0]) / ln * WALL_INTO_MM, end[1] + (into[1] - end[1]) / ln * WALL_INTO_MM)
        zone = [placer.uv(p.X, p.Y) for p in poly]
        how = placer.put(tag, ref, iv(ttype.Id), zone, target, end, "always", False, WALL_MAX_DIST_MM)
        if how in ("far", "crowded"):
            # the tag made a moment ago in this run is taken back (nothing of the user's is touched)
            try:
                doc.Delete(tag.Id)
            except Exception:
                pass
            rep["notes"].append(T("wall_far", lang, wi.wall.Id.ToString(), wi.wall.WallType.Name))
            continue
        done.add(elem_key(wi.src, wi.wall))
        rep["tags"] += 1
        try:
            wt = wi.wall.WallType
            if not mark_of(wi) and wt.Name not in blank:
                blank.add(wt.Name)
                rep["notes"].append(T("blank", lang, wt.Name))
        except Exception:
            pass
    if no_mark:
        rep["notes"].append(T("no_mark", lang, u", ".join(no_mark)))


def tag_view(doc, view, cfg, ttypes, rep):
    """Door / window / wall tags in one view (inside the caller's transaction)."""
    lang = cfg.get("lang") or "en"
    z = AD.cut_z(view)
    crop = AD.crop_xy(view)
    srcs = AD.sources(doc, view, cfg.get("include_links", True))
    walls = _all_walls(doc, view, srcs, crop, z)
    opens = []
    for src in srcs:
        for bic in (DB.BuiltInCategory.OST_Doors, DB.BuiltInCategory.OST_Windows):
            col = src.collector(view)
            for fi in list(col.OfCategory(bic).WhereElementIsNotElementType()):
                if src.link is None or AD.link_elem_in_view(src, fi, z, crop):
                    opens.append((src, fi))
    placer = Placer(doc, view, cfg, [w for w, _f in walls], opens, srcs)
    done = tagged_keys(doc, view) if cfg.get("skip_tagged", True) else set()
    hidden = _hide_unused_links(doc, view, cfg, srcs, walls, opens)
    try:
        _tag_kinds(doc, view, cfg, srcs, crop, z, walls, placer, ttypes, done, rep, lang)
    finally:
        if hidden:
            try:
                view.DisableTemporaryViewMode(DB.TemporaryViewMode.TemporaryHideIsolate)
            except Exception:
                pass


# speed 2026-11-07: Revit takes ~6.5 s to make ONE tag on a linked element while the view shows all
# P5's 35 link copies (it works through every shown link each time), ~1.25 s with only the link that
# holds the element shown. So while tags are made, links holding nothing to tag are hidden for the
# moment (Revit's temporary hide, undone right after; nothing else reads view visibility then).
_TAG_ELEM_CATS = {"ceilings": ("OST_Ceilings",), "floors": ("OST_Floors",), "spots": ("OST_Floors",),
                  "skirting": ("OST_Floors", "OST_Walls")}


def _hide_unused_links(doc, view, cfg, srcs, walls, opens):
    """Hide (temporarily) the link instances that hold nothing this view's tags point at.
    Returns True when something was hidden. Skipped when the user has a temporary hide on."""
    try:
        if view.IsTemporaryHideIsolateActive():
            return False
    except Exception:
        return False
    need = set()
    tags = cfg.get("tags") or []
    if "doors" in tags or "windows" in tags:
        for src, _fi in opens:
            if src.link is not None:
                need.add(iv(src.link.Id))
    if "walls" in tags:
        for wi, _f in walls:
            if wi.src.link is not None:
                need.add(iv(wi.src.link.Id))
    cats = set()
    for k in tags:
        cats.update(_TAG_ELEM_CATS.get(k, ()))
    for src in srcs:
        if src.link is None or iv(src.link.Id) in need or not cats:
            continue
        for c in cats:
            try:
                col = src.collector(view, True).OfCategory(getattr(DB.BuiltInCategory, c)) \
                    .WhereElementIsNotElementType()
                if col.FirstElement() is not None:
                    need.add(iv(src.link.Id))
                    break
            except Exception:
                need.add(iv(src.link.Id))      # unsure: keep it shown
                break
    from System.Collections.Generic import List
    hide = List[DB.ElementId]()
    for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        try:
            if iv(li.Id) not in need and not li.IsHidden(view):
                hide.Add(li.Id)
        except Exception:
            continue
    if hide.Count == 0:
        return False
    try:
        view.HideElementsTemporary(hide)
        return True
    except Exception:
        return False


def _tag_kinds(doc, view, cfg, srcs, crop, z, walls, placer, ttypes, done, rep, lang):
    _tag_openings(doc, view, cfg, srcs, crop, z, walls, placer, ttypes, done, rep, lang)
    if "walls" in cfg["tags"] and ttypes.get("walls") is not None:
        _tag_walls(doc, view, cfg, srcs, walls, placer, ttypes["walls"], done, rep, lang)
    if "ceilings" in cfg["tags"] and ttypes.get("ceilings") is not None:
        _tag_ceilings(doc, view, cfg, srcs, placer, ttypes["ceilings"], done, rep, lang)
    if ("floors" in cfg["tags"] and ttypes.get("floors") is not None) or \
            ("spots" in cfg["tags"] and ttypes.get("spots") is not None) or \
            ("skirting" in cfg["tags"] and ttypes.get("skirting") is not None):
        _tag_floors(doc, view, cfg, srcs, placer, ttypes, done, rep, lang)


# ---------------------------------------------------------------------------
# ceiling tags (MẶT BẰNG TRẦN, user 2026-11-04): one 2-line tag (code + height) per room, at the
# room centre (ARV / FPT rule: centre of the room's largest rectangle; here the inside point
# farthest from the room's edges, `Cần xác nhận lại`), no leader, clear of lights
# ---------------------------------------------------------------------------
LIGHT_HALF_MM = 100.0        # model mm: half size of the area a light keeps free of ceiling tags
LIGHT_CLEAR_PAPER_MM = 0.5   # + this much paper clearance (the placer adds its own 1 mm gap on top) (user, P5 ACD.04.08: the tag 1.5 mm off a light
                             # was moved into the open space between the light rows). 300 / 3.0 -> 100 / 1.8
                             # after P5 ACD.04.11: the user put the CG-01 tag between four downlights,
                             # its edge 3.3 mm (paper) from a light centre; 300 / 3.0 kept 7 mm and pushed
                             # the tag out with a leader. `Cần xác nhận lại`
DRAFT_PIECE_MM = 1.5         # paper mm: detail lines are blocked in pieces this long
DRAFT_ITEM_MAX_MM = 40.0     # paper mm: detail items up to this size are obstacles (bigger = background)
LIGHT_BICS = ("OST_LightingFixtures", "OST_LightingDevices", "OST_DuctTerminal", "OST_FireAlarmDevices",
              "OST_Sprinklers")


def _room_centre(poly, n=16, crop=None):
    """Inside point of the polygon farthest from its edges (grid search). With `crop` (a polygon),
    only the part of the room inside it counts and the crop's edges count as edges too: a lobby
    cut by the view border gets its tag in the middle of what shows (P5 HẦM 1 Sảnh, 66 % in view)."""
    xs = [p.X for p in poly]
    ys = [p.Y for p in poly]
    edges = [(poly[k], poly[(k + 1) % len(poly)]) for k in range(len(poly))]
    if crop:
        edges += [(crop[k], crop[(k + 1) % len(crop)]) for k in range(len(crop))]
    best, bd = None, -1.0
    for i in range(n):
        for j in range(n):
            x = min(xs) + (max(xs) - min(xs)) * (i + 0.5) / n
            y = min(ys) + (max(ys) - min(ys)) * (j + 0.5) / n
            q = DB.XYZ(x, y, 0)
            if not AD._pip(q, poly):
                continue
            if crop and not AD._pip(q, crop):
                continue
            dmin = None
            for a, b in edges:
                ab = b - a
                L2 = ab.X * ab.X + ab.Y * ab.Y
                t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((x - a.X) * ab.X + (y - a.Y) * ab.Y) / L2))
                dx, dy = x - (a.X + ab.X * t), y - (a.Y + ab.Y * t)
                d = (dx * dx + dy * dy) ** 0.5
                if dmin is None or d < dmin:
                    dmin = d
            if dmin is not None and dmin > bd:
                best, bd = q, dmin
    return best


def _ceilings(doc, view, srcs):
    """[(src, ceiling, [bottom faces])] near the view."""
    out = []
    for src in srcs:
        try:
            # floor height, not cut height: linked ceilings hang far above the cut plane (P5 2026-11-05)
            els = list(src.collector(view, True).OfCategory(DB.BuiltInCategory.OST_Ceilings).WhereElementIsNotElementType())
        except Exception:
            continue
        for el in els:
            faces = []
            try:
                for r in DB.HostObjectUtils.GetBottomFaces(el):
                    f = el.GetGeometryObjectFromReference(r)
                    if f is not None:
                        faces.append(f)
            except Exception:
                pass
            if faces:
                out.append((src, el, faces))
    return out


def _covers(src, faces, p):
    """The ceiling's bottom face lies over host XY point p."""
    try:
        q = src.tr.Inverse.OfPoint(DB.XYZ(p.X, p.Y, 0))
    except Exception:
        return False
    for f in faces:
        try:
            bb = f.GetBoundingBox()
            z = f.Evaluate((bb.Min + bb.Max).Multiply(0.5)).Z
            r = f.Project(DB.XYZ(q.X, q.Y, z))
            if r is not None and r.Distance < 0.01:
                return True
        except Exception:
            continue
    return False


CEIL_MIN_VISIBLE_ROOM = 0.9  # an ordinary room needs this much in view for its ceiling tag
CEIL_MIN_SHOWN_M2 = 2.0      # a ceiling with no room under it: this much of it in view (m²; P5 TẦNG 4:
                             # the lobby ceiling is 26 % of 99.5 m² in view, the WC ceilings ~0.8 m²)
CEIL_MIN_SHOWN_M2_ROOM = 1.0 # a common area (lobby, Phòng đệm…): this much of it in view (m²)
COMMON_WORDS = (u"sanh", u"hanh lang", u"lobby", u"corridor", u"khu vuc chung", u"buong thang", u"thang bo",
                u"loi thang", u"cau thang", u"stair", u"phong dem")


def _is_common(name, num):
    t = plain(u"%s %s" % (name or u"", num or u""))
    if t.startswith(u"chung") or u" chung" in t:
        return True
    for w in COMMON_WORDS:
        if w in t:
            return True
    return False


CEIL_MIN_TAG_M2 = 1.0        # a ceiling with no room under it gets a tag only from this size
CEIL_OUTSIDE_SHARE = 0.5     # below this share in view a ceiling counts as "mostly outside" (user, P5
                             # ACD.04.05); 0.5 `Cần xác nhận lại`
CEIL_MIN_VISIBLE = 0.05      # a room showing this much in the view gets its ceiling tag (on the visible part)
CEIL_ROOM_SHOWN_KEEP_M2 = 8.0  # a room showing at least this much (m²) is not "mostly outside", whatever its
                               # share (user, P5 ACD.04.11: the corridor ceiling CG-01 lay in a 274 m² room
                               # 'WC' 1935, 6 % = 16 m² in view, and got no tag; the user tagged it by hand).
                               # 8 m² `Cần xác nhận lại`


def _crop_poly(view):
    crop = AD.crop_xy(view)
    if crop is None:
        return None
    poly = getattr(crop, "poly", None)
    if poly:
        return poly
    return [DB.XYZ(crop[0], crop[1], 0), DB.XYZ(crop[2], crop[1], 0), DB.XYZ(crop[2], crop[3], 0),
            DB.XYZ(crop[0], crop[3], 0)]


def _face_poly(src, faces):
    """Outer loop of a ceiling's bottom face in host XY (largest loop of the first face)."""
    best = None
    for f in faces:
        try:
            for loop in f.GetEdgesAsCurveLoops():
                pts = []
                for c in loop:
                    for q in list(c.Tessellate())[:-1]:
                        pts.append(AD.xy(src.tr.OfPoint(q)))
                if len(pts) >= 3:
                    ar = abs(AD._poly_area(pts))
                    if best is None or ar > best[0]:
                        best = (ar, pts)
        except Exception:
            continue
    return best[1] if best else None


def _tag_ceilings(doc, view, cfg, srcs, placer, ttype, done, rep, lang):
    ceils = _ceilings(doc, view, srcs)
    if not ceils:
        return
    cpoly = _crop_poly(view)
    cz = AD.cut_z(view)
    # lights and devices are off-limits for ceiling tags
    for src in srcs:
        for nm in LIGHT_BICS:
            try:
                els = list(src.collector(view, True).OfCategory(getattr(DB.BuiltInCategory, nm))
                           .WhereElementIsNotElementType())
            except Exception:
                continue
            for e in els:
                # a small box round the light's centre, and only lights of this floor: the P5 light
                # family's bounding box is 3 x 3 m and the stacked TẦNG 4-18 link copies brought the
                # lights of the floors above / below (TẦNG 4: no free spot in the lobby)
                try:
                    q = src.tr.OfPoint(e.Location.Point)
                except Exception:
                    continue
                if not AD.on_floor(view, q.Z):
                    continue
                if view.ViewType == DB.ViewType.CeilingPlan and q.Z < cz - 1.0 / AD.FT:
                    continue                      # below the cut plane: not shown (P5 ACD.04.11 sprinkler at 0 mm)
                c = placer.uv(q.X, q.Y)
                hw = LIGHT_HALF_MM / float(view.Scale or 50) + LIGHT_CLEAR_PAPER_MM   # paper mm
                placer.hard.append((c[0] - hw, c[1] - hw, c[0] + hw, c[1] + hw))
    rooms = AD._room_polys(doc, view, srcs, {"room_ids": None, "_selection": []})
    r_, u_ = AD.unit(view.RightDirection), AD.unit(view.UpDirection)
    min_vis = CEIL_MIN_VISIBLE
    z = view.GenLevel.Elevation if view.GenLevel else 0.0
    used = set()
    tagged_any = set()

    def make(src, el, c, zone_poly, where):
        key = elem_key(src, el)
        try:
            ref = src.ref(DB.Reference(el))
            tag = _new_tag(doc, view, ttype, ref, DB.XYZ(c.X, c.Y, z))
        except Exception as e:
            rep["notes"].append(T("tag_fail", lang, T("ceiling", lang), el.Id.ToString(),
                                  (u"%s" % e).split("\n")[0][:80]))
            return
        tgt = placer.uv(c.X, c.Y)
        zone = [placer.uv(p.X, p.Y) for p in zone_poly]
        # inside the room / ceiling when it fits, else just outside with a leader (P5 TẦNG 4: 8 of 10
        # tags found no free spot inside small WCs / Phòng đệm with 'never')
        try:
            how = placer.put(tag, ref, iv(ttype.Id), zone, tgt, tgt, "auto", True)
        except Exception as e:
            # 2026-11-06 (P5 A-04.01, HẦM 3 TRẦN): a tag on the LINKED lobby ceiling had no box in the
            # view (not shown there), so measuring it failed and the error rolled back every ceiling tag
            # of the view. Now only that tag, made just above in this run, is taken out again; the
            # other ceilings still get theirs.
            try:
                doc.Delete(tag.Id)
            except Exception:
                pass
            rep["notes"].append(T("tag_fail", lang, T("ceiling", lang), el.Id.ToString(),
                                  (u"tag not shown in this view (%s)" % e).split("\n")[0][:80]))
            return
        rep["tags"] += 1
        tagged_any.add(key)
        if how == "crowded":
            rep["notes"].append(T("crowded", lang, T("ceiling", lang), u"%s (%s)" % (el.Id.ToString(), where)))

    for poly, name, num, _r in rooms:
        # rooms of the next apartment that just poke into the view get no tag (P5 TẦNG 4); common
        # areas (lobby, corridor…) only need to show a little (as Hoàn thiện phòng, user 2026-11-03)
        share = AD._visible_share(poly, view, r_, u_)
        if _is_common(name, num):
            if share * abs(AD._poly_area(poly)) * 0.092903 < CEIL_MIN_SHOWN_M2_ROOM:
                continue
        elif share < CEIL_MIN_VISIBLE_ROOM:
            continue
        c = _room_centre(poly, crop=cpoly)
        if c is None or not placer.crop_xy(c.X, c.Y):
            continue
        for src, el, faces in ceils:
            key = elem_key(src, el)
            if key in done or (key, num) in used:
                continue
            if _covers(src, faces, c):
                used.add((key, num))
                make(src, el, c, poly, u"%s %s" % (num, name))
                break
    # ceilings no room centre reached (no room there): one tag at the ceiling's own middle
    for src, el, faces in ceils:
        key = elem_key(src, el)
        if key in done or key in tagged_any:
            continue
        fpoly = _face_poly(src, faces)
        if not fpoly:
            continue
        if abs(AD._poly_area(fpoly)) * 0.092903 < CEIL_MIN_TAG_M2:
            continue                          # a bulkhead strip / small piece: no tag of its own
        shown = AD._visible_share(fpoly, view, r_, u_) * abs(AD._poly_area(fpoly)) * 0.092903
        if shown < CEIL_MIN_SHOWN_M2:
            continue                          # hardly in the view (P5 TẦNG 4: neighbours' WC ceilings)
        c = _room_centre(fpoly, crop=cpoly)       # middle of the visible part of the ceiling
        if c is None or not placer.crop_xy(c.X, c.Y):
            continue
        # the visible part lies in a room that is mostly outside the view: the ceiling belongs to that
        # room, so it gets no tag here either (user, P5 ACD.04.05: both 2650 tags of the neighbouring
        # bedrooms deleted, "ceiling mostly outside")
        # Only for a ceiling that is itself mostly outside (TẦNG 4 neighbours: 2-8 % in view). P5 HẦM 3
        # ACD.04.08: the lobby ceiling (68 % in view) lay inside the car-park room's outline (the core
        # is a hole in that room, and the room test reads only the outer loop).
        # Every ceiling now (not only one mostly outside): P5 ACD.04.11, the WC ceiling CT-02 was 58 % in
        # view, so the room test was skipped and it got a tag; its room WC 1929 shows 58 % (5 m²), under
        # the 90 % room rule, and the user deleted the tag. A big room that shows a lot (the HẦM 3 car
        # park, ACD.04.11 'WC' 1935) is kept by CEIL_ROOM_SHOWN_KEEP_M2 below.
        skip = False
        for poly, name, num, _r in rooms:
            if not AD._pip(c, poly):
                continue
            share = AD._visible_share(poly, view, r_, u_)
            room_shown = share * abs(AD._poly_area(poly)) * 0.092903
            if _is_common(name, num):
                skip = room_shown < CEIL_MIN_SHOWN_M2_ROOM
            else:
                skip = share < CEIL_MIN_VISIBLE_ROOM and room_shown < CEIL_ROOM_SHOWN_KEEP_M2
            break
        if skip:
            continue
        make(src, el, c, fpoly, u"no room")


# ---------------------------------------------------------------------------
# floor finish tags + spot elevations (MẶT BẰNG LÁT SÀN, user 2026-11-04, "Group A")
# The office's own lát sàn views (P5 A.CD.14.02 / .04 / .05, A.CD.13.04, all 1:50) carry one keynote
# tag 'AV_Keynote Tag : Keynote Number - Finishes Floor' per finish floor (no leader inside the floor,
# a leader on the narrow FS-02 sills) and 2-3 spot elevations 'AV-Spot Elevation- SFL _H 2' (no leader)
# on the finish floor. The rules below are a first guess from those views: `Cần xác nhận lại`.
# ---------------------------------------------------------------------------
FLOOR_NEAR_MM = 600.0        # finish floors whose box reaches within this of the view's level
FLOOR_MIN_VISIBLE = 0.9      # a floor this much in view is tagged whatever its size (FS-02 sills: 0.2 m²)
FLOOR_MIN_SHOWN_M2 = 2.0     # a floor partly in view: tagged when this much of it shows (as ceilings)
FLOOR_OUTSIDE_SHARE = 0.5    # below this share, a floor whose visible part lies in a room mostly outside
                             # the view is left to that room's own plan (as ceilings, ACD.04.05)
FLOOR_SPOT_MIN_M2 = 1.0      # spot elevation only on floors showing this much (no spots on sills)
FLOOR_JOIN_MM = 50.0         # pieces of the same type + height this close count as one floor (one tag)
FLOOR_ZONE_MIN_MM = 4.0      # paper mm: smallest half size of the search square on a cut-off floor


def _floor_type_name(t):
    try:
        p = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
        return (p.AsString() or u"") if p is not None else u""
    except Exception:
        return u""


def _is_finish_floor(t):
    """A finish floor: its type has a keynote (FT-01, FS-02, FP-03, FM-01…) and its name is not a
    structural slab (FA_FS_…). The 'Structural' tick is not used: P5 has finish floors with it on."""
    if t is None:
        return False
    try:
        kp = t.get_Parameter(DB.BuiltInParameter.KEYNOTE_PARAM)
        kn = (kp.AsString() or u"").strip() if kp is not None else u""
    except Exception:
        kn = u""
    if not kn:
        return False
    return not plain(_floor_type_name(t)).startswith(u"fa fs")


def _floor_filter(src, view, lev):
    """Box filter in the source's coordinates: crop box (+ 0.5 m) x level +/- FLOOR_NEAR_MM. The
    shared link pre-filter (Src.collector) keeps only items near the cut plane, floors lie below it."""
    crop = AD.crop_xy(view)
    inv = src.tr.Inverse
    m = 500.0 / FT
    if crop:
        xs, ys = (crop[0] - m, crop[2] + m), (crop[1] - m, crop[3] + m)
    else:
        xs, ys = (-1e6, 1e6), (-1e6, 1e6)
    pts = []
    for x in xs:
        for y in ys:
            for zz in (lev - FLOOR_NEAR_MM / FT, lev + FLOOR_NEAR_MM / FT):
                pts.append(inv.OfPoint(DB.XYZ(x, y, zz)))
    lo = DB.XYZ(min([q.X for q in pts]), min([q.Y for q in pts]), min([q.Z for q in pts]))
    hi = DB.XYZ(max([q.X for q in pts]), max([q.Y for q in pts]), max([q.Z for q in pts]))
    return DB.BoundingBoxIntersectsFilter(DB.Outline(lo, hi))


def _top_face(src, el):
    """(host XY outline, Reference usable in the host view, face, top z host) of the floor's largest
    top face, or None."""
    best = None
    try:
        refs = list(DB.HostObjectUtils.GetTopFaces(el))
    except Exception:
        return None
    for r in refs:
        try:
            f = el.GetGeometryObjectFromReference(r)
            loops = list(f.GetEdgesAsCurveLoops()) if f is not None else []
        except Exception:
            continue
        for loop in loops:
            pts, zs = [], []
            for c in loop:
                for q in list(c.Tessellate())[:-1]:
                    h = src.tr.OfPoint(q)
                    pts.append(AD.xy(h))
                    zs.append(h.Z)
            if len(pts) >= 3:
                ar = abs(AD._poly_area(pts))
                if best is None or ar > best[0]:
                    best = (ar, pts, r, f, max(zs))
    if best is None:
        return None
    return best[1], src.ref(best[2]), best[3], best[4]


def _z_on(src, face, p, dflt):
    """Height (host) of the floor's top face over host XY point p."""
    try:
        q = src.tr.Inverse.OfPoint(DB.XYZ(p.X, p.Y, 0))
        bb = face.GetBoundingBox()
        z0 = face.Evaluate((bb.Min + bb.Max).Multiply(0.5)).Z
        r = face.Project(DB.XYZ(q.X, q.Y, z0))
        if r is not None:
            return src.tr.OfPoint(r.XYZPoint).Z
    except Exception:
        pass
    return dflt


def _edge_dist(q, poly, crop=None):
    """Distance from XY point q to the nearest edge of poly (and of the crop outline)."""
    edges = [(poly[k], poly[(k + 1) % len(poly)]) for k in range(len(poly))]
    if crop:
        edges += [(crop[k], crop[(k + 1) % len(crop)]) for k in range(len(crop))]
    dmin = None
    for a, b in edges:
        ab = b - a
        L2 = ab.X * ab.X + ab.Y * ab.Y
        t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((q.X - a.X) * ab.X + (q.Y - a.Y) * ab.Y) / L2))
        dx, dy = q.X - (a.X + ab.X * t), q.Y - (a.Y + ab.Y * t)
        d = (dx * dx + dy * dy) ** 0.5
        if dmin is None or d < dmin:
            dmin = d
    return dmin or 0.0


def _boxes_near(a, b, tol):
    return not (a[2] + tol < b[0] or b[2] + tol < a[0] or a[3] + tol < b[1] or b[3] + tol < a[1])


def _polys_touch(a, b, tol):
    """Two floor outlines (XYZ lists) touch: a corner of one lies within tol of an edge of the other.
    Boxes alone joined the P5 LT02 TẦNG 1 lobby with a room behind a wall (user added its tag by hand)."""
    for pa, pb in ((a, b), (b, a)):
        for q in pa:
            if _edge_dist(q, pb) <= tol:
                return True
    return False


def finish_floors(doc, view, srcs):
    """Finish floors of the view, grouped: [{"pieces": [...], "type": name, "key": keynote}], each
    piece {"src", "el", "poly", "ref", "face", "z", "m2", "share", "shown"}; biggest shown first."""
    lev = view.GenLevel.ProjectElevation if view.GenLevel else 0.0
    r_, u_ = AD.unit(view.RightDirection), AD.unit(view.UpDirection)
    cands = []
    for src in srcs:
        try:
            els = list(DB.FilteredElementCollector(src.doc).OfCategory(DB.BuiltInCategory.OST_Floors)
                       .WhereElementIsNotElementType().WherePasses(_floor_filter(src, view, lev)))
        except Exception:
            continue
        for el in els:
            try:
                t = src.doc.GetElement(el.GetTypeId())
                if not _is_finish_floor(t):
                    continue
                tf = _top_face(src, el)
                if tf is None:
                    continue
                poly, ref, face, z = tf
                if abs(z - lev) > FLOOR_NEAR_MM / FT:
                    continue
                m2 = abs(AD._poly_area(poly)) * 0.092903
                share = AD._visible_share(poly, view, r_, u_)
                if share <= 0.0:
                    continue
                xs = [p.X for p in poly]
                ys = [p.Y for p in poly]
                kp = t.get_Parameter(DB.BuiltInParameter.KEYNOTE_PARAM)
                cands.append({"src": src, "el": el, "poly": poly, "ref": ref, "face": face, "z": z,
                              "m2": m2, "share": share, "shown": m2 * share, "tid": iv(t.Id),
                              "type": _floor_type_name(t), "key": (kp.AsString() or u"").strip(),
                              "box": (min(xs), min(ys), max(xs), max(ys))})
            except Exception:
                continue
    # same type + same height + touching = one floor (P5 lift lobby: FT-01 in 5 pieces)
    parent = list(range(len(cands)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    tol = FLOOR_JOIN_MM / FT
    for i in range(len(cands)):
        for j in range(i + 1, len(cands)):
            a, b = cands[i], cands[j]
            if a["src"].name != b["src"].name or a["tid"] != b["tid"] or abs(a["z"] - b["z"]) > 1.0 / FT:
                continue
            if _boxes_near(a["box"], b["box"], tol) and _polys_touch(a["poly"], b["poly"], tol):
                parent[root(i)] = root(j)
    groups = {}
    for i, c in enumerate(cands):
        groups.setdefault(root(i), []).append(c)
    out = []
    for k in groups:
        pcs = sorted(groups[k], key=lambda c: -c["shown"])
        shown = 0.0
        for c in pcs:
            shown += c["shown"]
        out.append({"pieces": pcs, "type": pcs[0]["type"], "key": pcs[0]["key"], "shown": shown})
    out.sort(key=lambda g: -g["shown"])
    return out


def spot_types(doc):
    """[(type, label, times used)] of spot elevation types, best first: 'SFL' in the name (P5 'AV-Spot
    Elevation- SFL _H 2'), then AV_ / AV- names, then most used."""
    used = {}
    for s in DB.FilteredElementCollector(doc).OfClass(DB.SpotDimension):
        try:
            k = iv(s.GetTypeId())
            used[k] = used.get(k, 0) + 1
        except Exception:
            continue
    rows = []
    for t in DB.FilteredElementCollector(doc).OfClass(DB.SpotDimensionType):
        try:
            if plain(t.FamilyName) != u"spot elevations":
                continue
        except Exception:
            continue
        lab = type_label(t)
        nm = plain(_floor_type_name(t))
        rank = 0 if u"sfl" in nm.split() or u" sfl" in u" " + nm else (1 if nm.startswith(u"av") else 2)
        rows.append((rank, -used.get(iv(t.Id), 0), lab, t))
    rows.sort(key=lambda r: (r[0], r[1], r[2]))
    return [(r[3], r[2], -r[1]) for r in rows]


def pick_spot_type(doc, wanted, notes, lang):
    rows = spot_types(doc)
    if not rows:
        notes.append(T("no_spot_type", lang))
        return None
    if wanted:
        for t, lab, _n in rows:
            if lab == wanted or plain(lab) == plain(wanted):
                return t
        notes.append(T("type_used", lang, u"spot", wanted, rows[0][1]))
    return rows[0][0]


def _spotted_keys(doc, view):
    """Floors that already have a spot elevation in the view."""
    keys = set()
    for s in AD.owned_by_view(doc, view, DB.SpotDimension):       # no visibility pass (speed)
        try:
            for r in s.References:
                li = r.LinkedElementId
                if li is not None and iv(li) > 0:
                    keys.add("L%d:%d" % (iv(r.ElementId), iv(li)))
                else:
                    keys.add("H%d" % iv(r.ElementId))
        except Exception:
            continue
    return keys


def _floor_seed(doc, view, keys, word=u"floor"):
    """A hand-placed ELEMENT keynote tag to copy into the view (Revit can't set Key Source and makes a
    keynote tag created by code blank; see RF.find_keynote_seed). The copy survives only when the element
    the seed tags is VISIBLE in this view (else Revit drops it: "Some tags were not copied because they
    could not find a host", and the attempt touched 152 path-of-travel lines / detail groups on P5), so a
    seed counts only when it lies in this view or tags one of `keys` (elem_key of the floors / walls in
    view; the office's tags point at LINKED floors). Best: in this view > 'floor' type > placed in a plan."""
    best = None
    for t in DB.FilteredElementCollector(doc).OfClass(DB.IndependentTag):
        try:
            if RF._key_source(t) != u"Element" or not t.TagText:
                continue
            here = t.OwnerViewId == view.Id
            if not here:
                ok = False
                for le in t.GetTaggedElementIds():
                    li = le.LinkInstanceId
                    if li is not None and iv(li) > 0:
                        k = "L%d:%d" % (iv(li), iv(le.LinkedElementId))
                    else:
                        k = "H%d" % iv(le.HostElementId)
                    if k in keys:
                        ok = True
                        break
                if not ok:
                    continue
            floor = word in plain(type_label(doc.GetElement(t.GetTypeId())))
            ov = doc.GetElement(t.OwnerViewId)
            plan = ov is not None and AD.is_plan(ov)
            rank = (0 if here else 4) + (0 if floor else 2) + (0 if plan else 1)
            if best is None or rank < best[0]:
                best = (rank, t)
                if rank == 0:
                    break
        except Exception:
            continue
    return best[1] if best else None


def _floor_tag_alt(doc):
    """Most used floor tag type whose family name says 'floor' (fallback when no hand-placed keynote
    tag can be copied)."""
    used = {}
    for t in DB.FilteredElementCollector(doc).OfClass(DB.IndependentTag):
        try:
            k = iv(t.GetTypeId())
            used[k] = used.get(k, 0) + 1
        except Exception:
            continue
    best = None
    for t in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_FloorTags).WhereElementIsElementType():
        try:
            if u"floor" not in plain(t.FamilyName):
                continue
        except Exception:
            continue
        n = used.get(iv(t.Id), 0)
        if best is None or n > best[0]:
            best = (n, t)
    return best[1] if best else None


def _tag_floors(doc, view, cfg, srcs, placer, ttypes, done, rep, lang):
    groups = finish_floors(doc, view, srcs)
    if not groups:
        return
    cpoly = _crop_poly(view)
    mode = RF.leader_mode(cfg.get("leader"))
    r_, u_ = AD.unit(view.RightDirection), AD.unit(view.UpDirection)
    rooms = None
    lvz = view.GenLevel.Elevation if view.GenLevel else 0.0
    ftype = ttypes.get("floors") if "floors" in cfg["tags"] else None
    stype = ttypes.get("spots") if "spots" in cfg["tags"] else None
    seed = alt = None
    if ftype is not None:
        keys = set()
        for g in groups:
            for q in g["pieces"]:
                keys.add(elem_key(q["src"], q["el"]))
        seed = _floor_seed(doc, view, keys)
        if seed is None:
            alt = _floor_tag_alt(doc)
            if alt is None:
                rep["notes"].append(T("no_seed_skip", lang))
                ftype = None
            else:
                rep["notes"].append(T("no_seed", lang, type_label(alt)))
    spotted = _spotted_keys(doc, view) if stype is not None else set()
    rep.setdefault("spots", 0)
    rep.setdefault("skirting", 0)
    # 1st pass: the floors this view annotates
    picks = []
    for g in groups:
        p = g["pieces"][0]                 # the piece showing most: tag + spot go there
        share = p["share"]
        if share < FLOOR_MIN_VISIBLE and g["shown"] < FLOOR_MIN_SHOWN_M2:
            continue
        c = _room_centre(p["poly"], crop=cpoly)
        if c is None or not placer.crop_xy(c.X, c.Y):
            continue
        if share < FLOOR_OUTSIDE_SHARE:
            if rooms is None:
                rooms = AD._room_polys(doc, view, srcs, {"room_ids": None, "_selection": []})
            skip = False
            for poly, name, num, _r in rooms:
                if not AD._pip(c, poly):
                    continue
                rs = AD._visible_share(poly, view, r_, u_)
                if _is_common(name, num):
                    skip = rs * abs(AD._poly_area(poly)) * 0.092903 < CEIL_MIN_SHOWN_M2_ROOM
                else:
                    skip = rs < CEIL_MIN_VISIBLE_ROOM
                break
            if skip:
                continue
        picks.append((g, p, c, share))
    # 2nd pass: skirting lines first, so the tags and spots keep clear of them
    sstyle = ttypes.get("skirting") if "skirting" in cfg["tags"] else None
    if sstyle is not None:
        try:
            _draw_skirting(doc, view, cfg, srcs, placer, sstyle, picks, rep, lang)
        except Exception as e:
            rep["notes"].append(T("skirt_fail", lang, (u"%s" % e).split("\n")[0][:100]))
    # 3rd pass: tags + spot elevations
    for g, p, c, share in picks:
        src, el = p["src"], p["el"]
        where = u"%s %s" % (g["key"], el.Id.ToString())
        # search zone: the whole floor when it is (almost) all in view, else a square round the middle of
        # its visible part (the grid search over a 250 m² lobby showing 4 % found no spot in that part)
        tgt = placer.uv(c.X, c.Y)
        if share >= FLOOR_MIN_VISIBLE:
            zone = [placer.uv(q.X, q.Y) for q in p["poly"]]
        else:
            half = max(FLOOR_ZONE_MIN_MM, 0.7 * _edge_dist(c, p["poly"], cpoly) / placer.s)
            zone = [(tgt[0] - half, tgt[1] - half), (tgt[0] + half, tgt[1] - half),
                    (tgt[0] + half, tgt[1] + half), (tgt[0] - half, tgt[1] + half)]
        keys = [elem_key(q["src"], q["el"]) for q in g["pieces"]]
        tagged = False
        for k in keys:
            if k in done:
                tagged = True
        # 1. keynote tag (inside the floor without leader; a sill too small for it gets a leader)
        if ftype is not None and not tagged:
            try:
                # tags need the floor ELEMENT reference (the top-face reference is for the spot only:
                # with it every tag type said "The reference can not be tagged")
                eref = src.ref(DB.Reference(el))
                if seed is not None:
                    tag = RF._new_label(doc, view, el, ftype, c.X, c.Y, lvz, seed=seed, ref=eref)
                else:
                    tag = _new_tag(doc, view, alt, eref, DB.XYZ(c.X, c.Y, lvz))
                # a copied tag keeps its old box until Revit regenerates: measured before, its size and
                # head offset came from the seed's place in the other view (P5 run 3: tags off the crop)
                doc.Regenerate()
                how = placer.put(tag, eref, u"fl%d:%s" % (p["tid"], tag.TagText or u""), zone, tgt, tgt, mode,
                                 False)
                for k in keys:
                    done.add(k)
                rep["tags"] += 1
                if how == "crowded":
                    rep["notes"].append(T("crowded", lang, T("floor", lang), where))
            except Exception as e:
                rep["notes"].append(T("tag_fail", lang, T("floor", lang), where, (u"%s" % e).split("\n")[0][:80]))
        # 2. spot elevation on the floor, next to the tag, no leader
        if stype is None or g["shown"] < FLOOR_SPOT_MIN_M2:
            continue
        has_spot = False
        for k in keys:
            if k in spotted:
                has_spot = True
        if has_spot:
            continue
        try:
            _place_spot(doc, view, placer, stype, p, c, zone, tgt, rep, lang, where)
        except Exception as e:
            rep["notes"].append(T("spot_fail", lang, where, (u"%s" % e).split("\n")[0][:80]))


def _new_spot(doc, view, stype, p, xy_pt):
    z = _z_on(p["src"], p["face"], xy_pt, p["z"])
    o = DB.XYZ(xy_pt.X, xy_pt.Y, z)
    sp = doc.Create.NewSpotElevation(view, p["ref"], o, o, o, o, False)
    if sp.GetTypeId() != stype.Id:
        sp.ChangeTypeId(stype.Id)
    return sp


def _place_spot(doc, view, placer, stype, p, c, zone, tgt, rep, lang, where):
    """Make the spot at the floor's middle, measure its symbol, move it (= make it again) to the nearest
    free spot inside the floor: the measured point stays on the floor, no leader (office sheets)."""
    sp = _new_spot(doc, view, stype, p, c)
    doc.Regenerate()
    bb = sp.get_BoundingBox(view)
    if bb is None:
        return
    b = placer.box(bb)
    o = placer.uv(c.X, c.Y)
    w, h = b[2] - b[0], b[3] - b[1]
    dx, dy = (b[0] + b[2]) / 2.0 - o[0], (b[1] + b[3]) / 2.0 - o[1]
    spot = RF.best_spot(w, h, [zone], (tgt[0] + dx, tgt[1] + dy), placer.hard, placer.soft, [],
                        placer.in_crop, "never", None)
    new_o = None
    if spot is not None and spot["inside"]:
        ox, oy = placer.xy(spot["c"][0] - dx, spot["c"][1] - dy)
        q = DB.XYZ(ox, oy, 0)
        if AD._pip(q, p["poly"]):
            new_o = q
    if new_o is None:
        doc.Delete(sp.Id)            # made a moment ago in this run; nothing of the user's is touched
        rep["notes"].append(T("spot_crowded", lang, where, p["type"]))
        return
    if abs(new_o.X - c.X) > 1e-6 or abs(new_o.Y - c.Y) > 1e-6:
        doc.Delete(sp.Id)
        sp = _new_spot(doc, view, stype, p, new_o)
    cx, cy = spot["c"]
    placer.hard.append((cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0))
    rep["tags"] += 1
    rep["spots"] += 1


# ---------------------------------------------------------------------------
# skirting lines (lát sàn, user 2026-11-04, P5 LT02 TẦNG 1 hand lines): a dashed detail line 'A-Hidden'
# SKIRT_OFFSET_MM 50 inside the wall face (masonry / concrete face: 40 mm from a 10 mm cladding = 50 from the
# concrete) along every wall of each annotated finish floor, broken where the wall has a door or an opening
# (the lift doors, DS1). Drawing lines only; the model is not changed (user: "your job is to annotate").
# ---------------------------------------------------------------------------
SKIRT_OFFSET_MM = 50.0       # line this far inside the VISIBLE wall face (cladding included; user's lines: 50 from
                             # plaster, 40 from the 10 mm lift cladding; Cần xác nhận lại)
SKIRT_STYLE = u"A-Hidden"    # line style of the user's hand lines
SKIRT_STEP_MM = 50.0         # sample spacing along a floor edge
SKIRT_PROBE_Z_MM = 30.0      # probe height above the finish floor top, inside the skirting band: doors and lift
                             # openings are cut down to the floor there, a recessed cabinet is not (P5 'Tu 840': at
                             # 300 mm its cut-out broke the line the user drew straight on)
SKIRT_REACH_MM = 400.0       # wall face looked for up to this far outside the floor edge
SKIRT_MIN_MM = 150.0         # shorter pieces are left out
SKIRT_SAME_MM = 20.0         # an existing line of the style this close and parallel = already drawn


def skirt_styles(doc):
    """Names of the line styles (Lines subcategories)."""
    out = []
    try:
        cat = doc.Settings.Categories.get_Item(DB.BuiltInCategory.OST_Lines)
        for sc in cat.SubCategories:
            out.append(sc.Name)
    except Exception:
        pass
    out.sort()
    return out


def pick_skirt_style(doc, wanted, notes, lang):
    """GraphicsStyle (projection) of the skirting line style: `wanted`, else 'A-Hidden', else a style with
    'hidden' in its name."""
    try:
        cat = doc.Settings.Categories.get_Item(DB.BuiltInCategory.OST_Lines)
    except Exception:
        return None
    subs = []
    for sc in cat.SubCategories:
        subs.append(sc)
    for name in (wanted, SKIRT_STYLE):
        if not name:
            continue
        for sc in subs:
            if sc.Name == name or plain(sc.Name) == plain(name):
                return sc.GetGraphicsStyle(DB.GraphicsStyleType.Projection)
    for sc in subs:
        if u"hidden" in plain(sc.Name):
            notes.append(T("type_used", lang, u"skirting", wanted or SKIRT_STYLE, sc.Name))
            return sc.GetGraphicsStyle(DB.GraphicsStyleType.Projection)
    notes.append(T("no_skirt_style", lang, wanted or SKIRT_STYLE))
    return None


def _solids_of(el, opt):
    sol = []
    for g in el.get_Geometry(opt):
        if isinstance(g, DB.Solid) and g.Volume > 1e-9:
            sol.append(g)
        elif isinstance(g, DB.GeometryInstance):
            for h in g.GetInstanceGeometry():          # family geometry, already in the element's position
                if isinstance(h, DB.Solid) and h.Volume > 1e-9:
                    sol.append(h)
    return sol


def _wall_solids(doc, view, srcs):
    """[(src, [solids in the source's coordinates], host XY box)] of what bounds a floor in view: walls (finish
    cladding included: the line is measured from the visible face) and columns (P5 LT02 TẦNG 1: the lobby's
    right side is partly a 300x1500 shear-wall column; the user's line runs along it). Doors and openings are
    cut out of the wall solids, so a probe through a door or a lift opening finds nothing."""
    z = AD.cut_z(view)
    crop = AD.crop_xy(view)
    opt = DB.Options()
    opt.DetailLevel = DB.ViewDetailLevel.Fine
    els = []
    for wi, _finish in _all_walls(doc, view, srcs, crop, z):
        els.append((wi.src, wi.wall))
    for src in srcs:
        for bic in (DB.BuiltInCategory.OST_StructuralColumns, DB.BuiltInCategory.OST_Columns):
            try:
                cols = list(src.collector(view).OfCategory(bic).WhereElementIsNotElementType())
            except Exception:
                continue
            for c in cols:
                if src.link is not None and not AD.link_elem_in_view(src, c, z, crop):
                    continue
                els.append((src, c))
    out = []
    for src, el in els:
        try:
            sol = _solids_of(el, opt)
            bb = el.get_BoundingBox(None)
            if not sol or bb is None:
                continue
            pts = [src.tr.OfPoint(q) for q in (bb.Min, bb.Max)]
            box = (min(pts[0].X, pts[1].X), min(pts[0].Y, pts[1].Y), max(pts[0].X, pts[1].X), max(pts[0].Y, pts[1].Y))
            out.append((src, sol, box))
        except Exception:
            continue
    return out


def _probe(solids, p, n_out, z):
    """Distance (feet) from host XY point p, along n_out (unit, host XY), to the first wall face, or None.
    The probe starts 100 mm inside the floor edge."""
    a = DB.XYZ(p.X - n_out.X * 100.0 / FT, p.Y - n_out.Y * 100.0 / FT, z)
    b = DB.XYZ(p.X + n_out.X * SKIRT_REACH_MM / FT, p.Y + n_out.Y * SKIRT_REACH_MM / FT, z)
    x0, x1 = min(a.X, b.X), max(a.X, b.X)
    y0, y1 = min(a.Y, b.Y), max(a.Y, b.Y)
    best = None
    opts = DB.SolidCurveIntersectionOptions()
    for src, sol, box in solids:
        if box[2] < x0 or box[0] > x1 or box[3] < y0 or box[1] > y1:
            continue
        try:
            inv = src.tr.Inverse
            ln = DB.Line.CreateBound(inv.OfPoint(a), inv.OfPoint(b))
        except Exception:
            continue
        for s in sol:
            try:
                res = s.IntersectWithCurve(ln, opts)
            except Exception:
                continue
            for k in range(res.SegmentCount):
                q = src.tr.OfPoint(res.GetCurveSegment(k).GetEndPoint(0))
                d = (q.X - a.X) * n_out.X + (q.Y - a.Y) * n_out.Y - 100.0 / FT
                if best is None or d < best:
                    best = d
    return best


def _existing_lines(doc, view, style):
    out = []
    for e in AD.owned_by_view(doc, view, DB.CurveElement):        # detail lines only (owner test below)
        try:
            if iv(e.OwnerViewId) != iv(view.Id) or e.LineStyle is None or iv(e.LineStyle.Id) != iv(style.Id):
                continue
            c = e.GeometryCurve
            if isinstance(c, DB.Line):
                out.append((AD.xy(c.GetEndPoint(0)), AD.xy(c.GetEndPoint(1))))
        except Exception:
            continue
    return out


def _already_drawn(a, b, lines):
    d = b - a
    L = d.GetLength()
    if L < 1e-9:
        return True
    d = d.Divide(L)
    for p, q in lines:
        e = q - p
        Le = e.GetLength()
        if Le < 1e-9 or abs(abs((e.X * d.X + e.Y * d.Y) / Le) - 1.0) > 0.01:
            continue
        n = DB.XYZ(-d.Y, d.X, 0)
        if abs((p - a).X * n.X + (p - a).Y * n.Y) > SKIRT_SAME_MM / FT:
            continue
        t0, t1 = sorted([(p - a).X * d.X + (p - a).Y * d.Y, (q - a).X * d.X + (q - a).Y * d.Y])
        if min(t1, L) - max(t0, 0.0) > 0.5 * L:
            return True
    return False


def _line_x(p, d, q, e):
    """Intersection of line p + t d with line q + s e (host XY), or None when parallel."""
    den = d.X * e.Y - d.Y * e.X
    if abs(den) < 1e-9:
        return None
    t = ((q.X - p.X) * e.Y - (q.Y - p.Y) * e.X) / den
    return DB.XYZ(p.X + d.X * t, p.Y + d.Y * t, 0)


def _skirt_runs(solids, poly, z, in_crop):
    """Per floor outline: [(a, b)] skirting pieces (host XY) SKIRT_OFFSET_MM inside the wall face."""
    n = len(poly)
    area = AD._poly_area(poly)
    edges = []
    for k in range(n):
        a, b = poly[k], poly[(k + 1) % n]
        v = b - a
        L = v.GetLength()
        if L < SKIRT_MIN_MM / FT:
            edges.append(None)
            continue
        d = v.Divide(L)
        # outward normal: the outline runs counter-clockwise when its area is positive
        n_out = DB.XYZ(d.Y, -d.X, 0) if area > 0 else DB.XYZ(-d.Y, d.X, 0)
        step = SKIRT_STEP_MM / FT
        m = max(1, int(L / step))
        hits = []
        for i in range(m):
            t = (i + 0.5) * L / m
            p = a + d.Multiply(t)
            if not in_crop(p.X, p.Y):
                hits.append(None)
                continue
            hits.append(_probe(solids, p, n_out, z))
        # runs of consecutive hits at the same face distance (± 20 mm)
        runs, cur = [], None
        for i, h in enumerate(hits):
            t0, t1 = i * L / m, (i + 1) * L / m
            if h is not None and cur is not None and abs(h - cur[2]) <= 20.0 / FT:
                cur[1] = t1
                cur[3].append(h)
            else:
                if cur is not None:
                    runs.append(cur)
                cur = [t0, t1, h, [h]] if h is not None else None
        if cur is not None:
            runs.append(cur)
        out = []
        for t0, t1, _h, hs in runs:
            if t1 - t0 < SKIRT_MIN_MM / FT:
                continue
            hs = sorted(hs)
            face = hs[len(hs) // 2]                      # median face distance outside the edge
            off = face - SKIRT_OFFSET_MM / FT             # line position: + outward / - inward of the edge
            out.append([t0, t1, off])
        edges.append({"a": a, "d": d, "L": L, "n": n_out, "runs": out})
    pieces = []
    for k in range(n):
        ed = edges[k]
        if ed is None:
            continue
        for r in ed["runs"]:
            t0, t1, off = r
            base = ed["a"] + ed["n"].Multiply(off)
            p0 = base + ed["d"].Multiply(t0)
            p1 = base + ed["d"].Multiply(t1)
            # at a corner of the floor the line meets the neighbour edge's line (inside corner or outside)
            for end, nb in ((0, (k - 1) % n), (1, (k + 1) % n)):
                near = t0 <= SKIRT_STEP_MM / FT if end == 0 else t1 >= ed["L"] - SKIRT_STEP_MM / FT
                ne = edges[nb]
                if not near or ne is None or not ne["runs"]:
                    continue
                nr = ne["runs"][-1] if end == 0 else ne["runs"][0]
                touches = nr[1] >= ne["L"] - SKIRT_STEP_MM / FT if end == 0 else nr[0] <= SKIRT_STEP_MM / FT
                if not touches:
                    continue
                x = _line_x(base, ed["d"], ne["a"] + ne["n"].Multiply(nr[2]), ne["d"])
                if x is None:
                    continue
                if end == 0:
                    p0 = x
                else:
                    p1 = x
            if (p1 - p0).GetLength() >= SKIRT_MIN_MM / FT:
                pieces.append([p0, p1])
    return _snap_corners(pieces)


SKIRT_SNAP_MM = 100.0        # piece ends this close to a corner meet exactly there


def _snap_corners(pieces):
    """Two pieces at an angle whose ends lie within SKIRT_SNAP_MM of their lines' crossing meet at that
    point (P5 LT02 TẦNG 1: the lift-side line ran 50 mm past the bottom line; small jogs in the floor outline
    leave the corner pieces on neighbouring edges)."""
    tol = SKIRT_SNAP_MM / FT
    for i in range(len(pieces)):
        for j in range(i + 1, len(pieces)):
            a0, a1 = pieces[i]
            b0, b1 = pieces[j]
            da, db = a1 - a0, b1 - b0
            if da.GetLength() < 1e-9 or db.GetLength() < 1e-9:
                continue
            da, db = da.Normalize(), db.Normalize()
            if abs(da.X * db.X + da.Y * db.Y) > 0.1:
                continue                        # not at an angle
            x = _line_x(a0, da, b0, db)
            if x is None:
                continue
            ka = 0 if (a0 - x).GetLength() <= (a1 - x).GetLength() else 1
            kb = 0 if (b0 - x).GetLength() <= (b1 - x).GetLength() else 1
            if (pieces[i][ka] - x).GetLength() <= tol and (pieces[j][kb] - x).GetLength() <= tol:
                pieces[i][ka] = x
                pieces[j][kb] = x
    out = []
    for p0, p1 in pieces:
        if (p1 - p0).GetLength() >= SKIRT_MIN_MM / FT:
            out.append((p0, p1))
    return out


def _draw_skirting(doc, view, cfg, srcs, placer, style, picks, rep, lang):
    """Skirting lines for the picked floors, then one boxed note per floor pointing at them."""
    solids = _wall_solids(doc, view, srcs)
    if solids:
        _skirt_lines(doc, view, cfg, solids, placer, style, picks, rep, lang)
    try:
        _skirt_notes(doc, view, cfg, placer, style, picks, rep, lang)
    except Exception as e:
        rep["notes"].append(T("skirt_fail", lang, (u"%s" % e).split("\n")[0][:100]))


def _skirt_lines(doc, view, cfg, solids, placer, style, picks, rep, lang):
    # existing lines of the style are kept and not drawn twice; "skirt_skip_existing": False is for tests
    # (compare the tool's lines with hand-drawn ones in the same view)
    have = _existing_lines(doc, view, style) if cfg.get("skirt_skip_existing", True) else []
    zl = view.GenLevel.Elevation if view.GenLevel else 0.0
    for g, _p, _c, _share in picks:
        if g["shown"] < FLOOR_SPOT_MIN_M2:
            continue                            # no skirting round a door sill
        for q in g["pieces"]:
            z = q["z"] + SKIRT_PROBE_Z_MM / FT           # just above this floor's top (host feet)
            for a, b in _skirt_runs(solids, q["poly"], z, placer.crop_xy):
                if _already_drawn(a, b, have):
                    continue
                try:
                    ln = DB.Line.CreateBound(DB.XYZ(a.X, a.Y, zl), DB.XYZ(b.X, b.Y, zl))
                    dc = doc.Create.NewDetailCurve(view, ln)
                    dc.LineStyle = style
                    have.append((a, b))
                    placer._line_pieces(ln)
                    rep["skirting"] += 1
                except Exception as e:
                    rep["notes"].append(T("skirt_fail", lang, (u"%s" % e).split("\n")[0][:100]))


# boxed note for the skirting (user 2026-11-04, P5 LT02 TẦNG 1): text 'BT-01' in 'AV_Arial_2.2mm_arrow_border'
# (border, filled arrow), one per room, inside it, with a straight leader square to the skirting line
SKIRT_TEXT = u"BT-01"                          # the user's note on the FT-01 lobby (kept for the window default)
SKIRT_MISSING = u"[Chờ bổ sung]"               # note text when the floor's finish has no skirting code yet


def parse_codes(text):
    """'FT-01=BT-01; FP-03=BT-02' (also ',' or new lines) -> {u'FT-01': u'BT-01', ...}."""
    out = {}
    for part in (text or u"").replace(u"\n", u";").replace(u",", u";").split(u";"):
        if u"=" not in part:
            continue
        k, v = part.split(u"=", 1)
        if k.strip() and v.strip():
            out[k.strip().upper()] = v.strip()
    return out


def codes_text(codes):
    keys = sorted((codes or {}).keys())
    return u"; ".join([u"%s=%s" % (k, codes[k]) for k in keys])
SKIRT_NOTE_TYPE = u"AV_Arial_2.2mm_arrow_border"
SKIRT_NOTE_INTO_MM = 11.0    # paper mm: middle of the note this far into the room from the line (user: box 8-14 mm)
SKIRT_NOTE_NEAR_MM = 30.0    # an existing note whose leader ends this close to a skirting line already labels it


def note_types(doc):
    """Text note type names, the usual skirting note type first, then 'border' types, AV_ names."""
    rows = []
    for t in DB.FilteredElementCollector(doc).OfClass(DB.TextNoteType):
        nm = _floor_type_name(t)
        p = plain(nm)
        rank = 0 if nm == SKIRT_NOTE_TYPE else (1 if u"border" in p else (2 if p.startswith(u"av") else 3))
        rows.append((rank, nm, t))
    rows.sort(key=lambda r: (r[0], r[1]))
    return rows


def pick_note_type(doc, wanted, notes, lang):
    rows = note_types(doc)
    if not rows:
        return None
    for _r, nm, t in rows:
        if wanted and (nm == wanted or plain(nm) == plain(wanted)):
            return t
    if wanted:
        notes.append(T("type_used", lang, u"skirting note", wanted, rows[0][1]))
    return rows[0][2]


def _seg_dist_xy(p, a, b):
    ab = b - a
    L2 = ab.X * ab.X + ab.Y * ab.Y
    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((p.X - a.X) * ab.X + (p.Y - a.Y) * ab.Y) / L2))
    q = DB.XYZ(a.X + ab.X * t, a.Y + ab.Y * t, 0)
    return (p - q).GetLength(), q, t


def _skirt_notes(doc, view, cfg, placer, style, picks, rep, lang):
    """One boxed note per floor whose skirting lines (the tool's or hand-drawn, same style) show, unless a note
    already points at one of them. Placed on a free spot inside the floor about SKIRT_NOTE_INTO_MM from the
    longest line, straight leader to the nearest point of that line."""
    ntype = pick_note_type(doc, cfg.get("skirt_note_type") or SKIRT_NOTE_TYPE, rep["notes"], lang)
    if ntype is None:
        return
    lines = _existing_lines(doc, view, style)
    if not lines:
        return
    ends = []
    for tn in AD.owned_by_view(doc, view, DB.TextNote):
        try:
            for ld in tn.GetLeaders():
                ends.append(AD.xy(ld.End))
        except Exception:
            continue
    # the note's text follows the floor finish (user 2026-11-05: "changes per finish")
    codes = {}
    raw = cfg.get("skirt_codes")
    if isinstance(raw, dict):
        for k in raw:
            codes[(u"%s" % k).strip().upper()] = (u"%s" % raw[k]).strip()
    else:
        codes = parse_codes(raw)
    missing = []
    zl = view.GenLevel.Elevation if view.GenLevel else 0.0
    rep.setdefault("skirt_notes", 0)
    for g, p, _c, share in picks:
        if g["shown"] < FLOOR_SPOT_MIN_M2:
            continue
        mine = []
        for a, b in lines:
            m = (a + b).Multiply(0.5)
            for q in g["pieces"]:
                if AD._pip(m, q["poly"]):
                    mine.append((a, b))
                    break
        if not mine:
            continue
        done_here = False
        for e in ends:
            for a, b in mine:
                if _seg_dist_xy(e, a, b)[0] <= SKIRT_NOTE_NEAR_MM / FT:
                    done_here = True
        if done_here:
            continue
        mine.sort(key=lambda s: -(s[1] - s[0]).GetLength())
        a, b = mine[0]
        m = (a + b).Multiply(0.5)
        d = (b - a).Normalize()
        nrm = DB.XYZ(-d.Y, d.X, 0)
        if not AD._pip(m + nrm.Multiply(100.0 / FT), p["poly"]):
            nrm = nrm.Negate()                   # toward the inside of the floor
        mu = placer.uv(m.X, m.Y)
        iu = placer.uv(m.X + nrm.X, m.Y + nrm.Y)
        L = math.hypot(iu[0] - mu[0], iu[1] - mu[1]) or 1.0
        tgt = (mu[0] + (iu[0] - mu[0]) / L * SKIRT_NOTE_INTO_MM, mu[1] + (iu[1] - mu[1]) / L * SKIRT_NOTE_INTO_MM)
        tx, ty = placer.xy(tgt[0], tgt[1])
        fcode = (g["key"] or u"").strip().upper()
        text = codes.get(fcode) or (cfg.get("skirt_text") or u"").strip() or SKIRT_MISSING
        if fcode not in codes and fcode not in missing:
            missing.append(fcode)
        try:
            note = DB.TextNote.Create(doc, view.Id, DB.XYZ(tx, ty, zl), text, ntype.Id)
            doc.Regenerate()
            bb = note.get_BoundingBox(view)
            box = placer.box(bb)
            w, h = box[2] - box[0], box[3] - box[1]
            cu = placer.uv(note.Coord.X, note.Coord.Y)
            dx, dy = (box[0] + box[2]) / 2.0 - cu[0], (box[1] + box[3]) / 2.0 - cu[1]   # box centre - coord
            if share >= FLOOR_MIN_VISIBLE:
                zone = [placer.uv(q.X, q.Y) for q in p["poly"]]
            else:
                half = 20.0
                zone = [(tgt[0] - half, tgt[1] - half), (tgt[0] + half, tgt[1] - half),
                        (tgt[0] + half, tgt[1] + half), (tgt[0] - half, tgt[1] + half)]
            spot = RF.best_spot(w, h, [zone], tgt, placer.hard, placer.soft, [], placer.in_crop, "never", None)
            c = spot["c"] if spot is not None else tgt
            nx, ny = placer.xy(c[0] - dx, c[1] - dy)
            note.Coord = DB.XYZ(nx, ny, zl)
            # leader from the box side facing the line, straight to the nearest point of the line
            side_r = (mu[0] - c[0]) * 1.0 > 0
            att = (c[0] + w / 2.0, c[1]) if side_r else (c[0] - w / 2.0, c[1])
            ax_, ay_ = placer.xy(att[0], att[1])
            _dd, q, _t = _seg_dist_xy(DB.XYZ(ax_, ay_, 0), a, b)
            ld = note.AddLeader(DB.TextNoteLeaderTypes.TNLT_STRAIGHT_R if side_r else DB.TextNoteLeaderTypes.TNLT_STRAIGHT_L)
            ld.End = DB.XYZ(q.X, q.Y, zl)
            placer.hard.append((c[0] - w / 2.0, c[1] - h / 2.0, c[0] + w / 2.0, c[1] + h / 2.0))
            rep["skirt_notes"] += 1
            if spot is None:
                rep["notes"].append(T("crowded", lang, u"skirting note", u"%s %s" % (g["key"], p["el"].Id.ToString())))
        except Exception as e:
            rep["notes"].append(T("skirt_fail", lang, (u"%s" % e).split("\n")[0][:100]))
    if missing:
        rep["notes"].append(T("skirt_nocode", lang, u", ".join(missing),
                              (cfg.get("skirt_text") or u"").strip() or SKIRT_MISSING))


def _legends(doc, views, out, guard, lang):
    """One material legend per sheet holding a run view (lib/av_finish_legend.py), placed under the sheet's
    keyplan. It lists the tagged finish codes of ALL the sheet's TƯỜNG XÂY, TRẦN and LÁT SÀN views (user
    2026-11-05: "add one for ceiling and wall", "Tagged only"); skirting notes only from the lát sàn views.
    Inside the run's TransactionGroup (same Ctrl+Z)."""
    kinds = KIND_ORDER       # 'tran' last: its word is the loosest match; 'tuong_san' = walls + floors
    sheets, on_sheet = {}, {}
    for vp in DB.FilteredElementCollector(doc).OfClass(DB.Viewport):
        sheets.setdefault(iv(vp.ViewId), iv(vp.SheetId))
        on_sheet.setdefault(iv(vp.SheetId), []).append(iv(vp.ViewId))
    by_sheet, skirt_ids, wall_ids = {}, {}, {}
    for v in views:
        sid = sheets.get(iv(v.Id))
        if sid is None:
            out["notes"].append(u"%s: not on a sheet, no legend." % v.Name)
            continue
        if sid in by_sheet:
            continue
        ids, sk, wl = [], [], []
        for n in on_sheet.get(sid, []):
            sv = doc.GetElement(AD.eid(n))
            if sv is None or not isinstance(sv, DB.ViewPlan):
                continue
            for k in kinds:
                if view_kind_ok(doc, sv, k):
                    ids.append(n)
                    if k in ("lat_san", "tuong_san"):
                        sk.append(n)
                    if k in ("tuong_xay", "tuong_san"):   # every wall shown -> GHI CHÚ TƯỜNG XÂY (user 2026-11-05)
                        wl.append(n)
                    break
        if ids:
            by_sheet[sid] = ids
            skirt_ids[sid] = sk
            wall_ids[sid] = wl
    out.setdefault("legends", [])
    for sid in sorted(by_sheet.keys()):
        sheet = doc.GetElement(AD.eid(sid))
        t = DB.Transaction(doc, "Auto annotate legend")
        if guard is not None:
            fo = t.GetFailureHandlingOptions()
            fo.SetFailuresPreprocessor(guard())
            t.SetFailureHandlingOptions(fo)
        t.Start()
        try:
            r = FL.make_legend(doc, sheet, by_sheet[sid], out["notes"], lang, skirt_view_ids=skirt_ids[sid],
                               wall_view_ids=wall_ids[sid])
            t.Commit()
            out["legends"].append(r)
            out["lines"] += r.get("items", 0)
        except Exception as e:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
            out["notes"].append(u"%s: legend failed (%s)." % (sheet.SheetNumber, (u"%s" % e).split("\n")[0][:120]))


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------
def existing_legend(doc, sheet):
    """The material legend this tool already made for the sheet (new or old name), or None."""
    names = [FL.legend_name(sheet)] + FL.old_legend_names(sheet)
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        try:
            if v.ViewType == DB.ViewType.Legend and FL.nfc(v.Name) in names:
                return v
        except Exception:
            continue
    return None


def legend_sheets(doc, sheet_ids, replace=False, lang="en", progress=None):
    """Material legend button (user 2026-11-05: "a button that auto makes the legend"): one legend per sheet
    from its TƯỜNG XÂY / TRẦN / LÁT SÀN plans, under the keyplan, nothing else annotated. A sheet that already
    has its legend is skipped, or with replace=True the old one is renamed (so descriptions typed into it are
    still read), the new one made, then the old one deleted. One TransactionGroup "AV Material legend".
    Returns {"legends": [rep], "replaced": [names], "skipped": [msg], "notes": [msg], "lines": n}."""
    out = {"legends": [], "replaced": [], "skipped": [], "notes": [], "lines": 0}
    guard = AD._guard()
    tg = DB.TransactionGroup(doc, "AV Material legend")
    tg.Start()
    try:
        for k, sid in enumerate(sheet_ids):
            sheet = doc.GetElement(AD.eid(sid))
            if sheet is None:
                continue
            if progress is not None and progress(k, len(sheet_ids), sheet.SheetNumber) is False:
                tg.RollBack()
                out["stopped"] = True
                return out
            first = None
            for vid in sheet.GetAllViewports():
                v = doc.GetElement(doc.GetElement(vid).ViewId)
                if isinstance(v, DB.ViewPlan) and any(view_kind_ok(doc, v, k) for k in KIND_ORDER):
                    first = v
                    break
            if first is None:
                out["skipped"].append(u"%s: no TƯỜNG XÂY / TRẦN / LÁT SÀN plan on it." % sheet.SheetNumber)
                continue
            old = existing_legend(doc, sheet)
            old_name = None
            if old is not None and not FL.on_any_sheet(doc, old):
                # 2026-11-17: the legend of a deleted sheet with this number: renamed out of the way (kept)
                t = DB.Transaction(doc, "Legend: set aside")
                t.Start()
                FL.set_aside_unplaced(doc, old, out["notes"], sheet.SheetNumber)
                t.Commit()
                old = existing_legend(doc, sheet)
            if old is not None:
                if not replace:
                    out["skipped"].append(u"%s: already has '%s'." % (sheet.SheetNumber, FL.nfc(old.Name)))
                    continue
                old_name = FL.nfc(old.Name)
                t = DB.Transaction(doc, "Legend: rename old")
                t.Start()
                old.Name = old_name + u" (old)"
                t.Commit()
            n0 = len(out.get("legends", []))
            _legends(doc, [first], out, guard, lang)
            made = len(out["legends"]) > n0 and out["legends"][-1].get("legend")
            if old is not None:
                t = DB.Transaction(doc, "Legend: delete old" if made else "Legend: keep old")
                t.Start()
                if made:
                    doc.Delete(old.Id)
                    out["replaced"].append(old_name)
                else:
                    old.Name = old_name
                t.Commit()
        if out["legends"] and any(r.get("legend") for r in out["legends"]):
            tg.Assimilate()
        else:
            tg.RollBack()
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise
    # the old legend overlaps its replacement until it is deleted: drop that note
    keep = []
    for n in out["notes"]:
        if u"(old)" not in n:
            keep.append(n)
    out["notes"] = keep
    return out


def run_views(doc, uidoc, inputs, view_ids, progress=None, per_view=None):
    """Annotate several plan views. One TransactionGroup "AV Auto annotate" (one Ctrl+Z);
    progress(i, n, name) returning False undoes everything.
    per_view: {view id: {"dims", "tags", "grids", "steps", "sides", "preset"}} = each view's own items
    (its plan type's preset, user 2026-11-05: many views / sheets in one run); missing keys and
    views come from `inputs`.
    Returns {"views": [per-view report], "skipped": [...], "notes": [...], "dims": n, "tags": n,
             "stopped": msg or None, "seconds": s}"""
    _USED.clear()
    _USED["on"] = True                 # tag usage counted once per run (see tag_types)
    AD.snapshot_on()                   # visible-element snapshots, fresh for this run (speed)
    try:
        return _run_views(doc, uidoc, inputs, view_ids, progress, per_view)
    finally:
        _USED.clear()
        AD.snapshot_off()


def _run_views(doc, uidoc, inputs, view_ids, progress=None, per_view=None):
    import time
    t0 = time.time()
    cfg = dict(DEFAULTS)
    cfg.update(inputs or {})
    lang = cfg.get("lang") or "en"
    ids = []
    for i in view_ids or []:
        n = int(i)
        if n not in ids:
            ids.append(n)
    if not ids:
        fail(T("no_views", lang))
    out = {"version": VERSION, "views": [], "skipped": [], "notes": [], "dims": 0, "tags": 0, "lines": 0,
           "stopped": None}
    per_view = dict((int(k), d) for k, d in (per_view or {}).items())
    vcfgs = {}
    views = []
    for n in ids:
        v = doc.GetElement(AD.eid(n))
        vc = dict(cfg)
        if n in per_view:
            vc["preset"] = ""        # its own plan type was chosen for it: never skipped as "not a TƯỜNG XÂY view"
        vc.update(per_view.get(n) or {})
        if v is None:
            out["skipped"].append(T("gone", lang, n))
        elif not AD.is_plan(v):
            out["skipped"].append(T("not_plan", lang, v.Name))
        elif not view_kind_ok(doc, v, vc.get("preset")):
            out["skipped"].append(T("not_preset", lang, v.Name, preset_label(vc.get("preset"))))
        else:
            views.append(v)
            vcfgs[n] = vc
    all_tags = set()
    for vc in vcfgs.values():
        all_tags.update(vc.get("tags") or [])
    ttypes = {}
    for kind in ("doors", "windows", "walls", "ceilings", "floors"):
        if kind in all_tags:
            ttypes[kind] = pick_tag_type(doc, kind, cfg.get(kind[:-1] + "_tag_type"), out["notes"], lang)
    if "spots" in all_tags:
        ttypes["spots"] = pick_spot_type(doc, cfg.get("spot_type"), out["notes"], lang)
    if "skirting" in all_tags:
        ttypes["skirting"] = pick_skirt_style(doc, cfg.get("skirt_style"), out["notes"], lang)
    active = doc.ActiveView
    act_id = iv(active.Id) if active is not None else 0
    guard = AD._guard()
    tg = DB.TransactionGroup(doc, "AV Auto annotate")
    tg.Start()
    try:
        for k, v in enumerate(views):
            if progress is not None and progress(k, len(views), v.Name) is False:
                out["stopped"] = T("stopped", lang, k, len(views))
                tg.RollBack()
                out["seconds"] = round(time.time() - t0, 1)
                return out
            tv = time.time()
            vc = vcfgs[iv(v.Id)]           # this view's settings (its own items when per_view gives them)
            rep = {"view": v.Name, "id": iv(v.Id), "scale": v.Scale, "dims": 0, "tags": 0,
                   "dim_skipped": [], "notes": []}
            if per_view.get(iv(v.Id), {}).get("label"):
                rep["preset"] = per_view[iv(v.Id)]["label"]
            modes = list(vc.get("dims") or [])
            if modes:
                if vc.get("grids") and "exterior" in modes:
                    modes.append("grids")
                dcfg = {"modes": modes, "sides": vc.get("sides"), "dim_type": vc.get("dim_type"),
                        "include_links": vc.get("include_links", True), "lang": lang, "view_id": iv(v.Id),
                        "use_selection": iv(v.Id) == act_id and bool(vc.get("use_selection", False)),
                        "room_min_visible": vc.get("room_min_visible"), "transaction": True,
                        "stagger_outer": vc.get("stagger_outer", True),
                        # ceiling plans: outer chains grid to grid (user, P5 ACD.04.08: a door face
                        # 250 mm past the last grid is "not relevant to the drawing" there)
                        "outer_within_grids": str(v.ViewType) == "CeilingPlan",
                        # wall plans: a side with no wall but a shear-wall column gets its row
                        "col_walls": str(v.ViewType) != "CeilingPlan"}
                for key in ("room_off_mm", "stagger", "offset_mm", "row_gap_mm", "min_seg_mm", "wall_ref",
                            "steps", "spaces"):
                    if key in vc:
                        dcfg[key] = vc[key]
                # lát sàn plans: no stepped rows unless asked for (user, P5 LT02 TẦNG 1: all the stepped pieces
                # deleted, "leave them out"). The window sends "steps" itself (chip off for LÁT SÀN).
                if "steps" not in (inputs or {}) and "steps" not in (per_view.get(iv(v.Id)) or {}) \
                        and view_kind_ok(doc, v, "lat_san"):
                    dcfg["steps"] = False
                try:
                    dr = AD.run(doc, uidoc, dcfg)
                    rep["dims"] = dr["count"]
                    rep["timing"] = dr.get("timing", {})
                    rep["dim_skipped"] = dr["skipped"]
                    rep["notes"].extend(dr["warnings"])
                except Exception as e:
                    rep["notes"].append(T("dim_fail", lang, (u"%s" % e).split("\n")[0][:120]))
            if ttypes and (vc.get("tags") or []):
                t = DB.Transaction(doc, "Auto annotate tags")
                if guard is not None:
                    fo = t.GetFailureHandlingOptions()
                    fo.SetFailuresPreprocessor(guard())
                    t.SetFailureHandlingOptions(fo)
                t.Start()
                try:
                    _tt = time.time()
                    tag_view(doc, v, vc, ttypes, rep)
                    t.Commit()
                    rep.setdefault("timing", {})["tags"] = round(time.time() - _tt, 1)
                except Exception as e:
                    if t.HasStarted() and not t.HasEnded():
                        t.RollBack()
                    rep["tags"] = 0
                    rep["notes"].append(u"tags: %s" % (u"%s" % e).split("\n")[0][:120])
            rep["seconds"] = round(time.time() - tv, 1)
            out["views"].append(rep)
            out["dims"] += rep["dims"]
            out["tags"] += rep["tags"]
            out["lines"] += rep.get("skirting", 0) + rep.get("skirt_notes", 0)   # lát sàn skirting lines + notes
        # material legend per sheet, from what the sheet's lát sàn views now carry (user 2026-11-05)
        leg_views = [v for v in views if "legend" in (vcfgs[iv(v.Id)].get("tags") or [])]
        if leg_views:
            _legends(doc, leg_views, out, guard, lang)
        if out["dims"] or out["tags"] or out["lines"]:
            tg.Assimilate()
        else:
            tg.RollBack()
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise
    out["seconds"] = round(time.time() - t0, 1)
    return out
