# -*- coding: utf-8 -*-
"""
Hoan thien phong  (room finishes on the active plan view) - shared logic
=======================================================================
Used by:
  - the pyRevit button  AV Tools > Annotate > Hoàn thiện phòng  (IronPython 2.7)
  - agent runs through  revit-tools/14_hoan-thien-phong/01_room_finish.py  (CPython 3)
so keep it Python 2/3 compatible (no f-strings, no sum()/all() over generators).

On a FLOOR plan it works with finish floors, on a CEILING plan with ceilings:
  1. scan(): every placed room of the view's level inside the view, and the finish
     element under (floor) / over (ceiling) the room's point, if any; whether that
     finish already has a label (tag) in this view inside the room.
  2. run():  - room WITH a finish but no label  -> places the label (tag);
             - room WITHOUT a finish (ticked, type chosen) -> builds the finish from the
               room boundary at the wall finish face (holes kept), then labels it.
Finish floors = floor types whose name starts with "FA_FF" (company code, setting
"type_prefix"); structural slabs are never treated as finishes.
New elements get Comments "agent:roomfinish:floor:<roomId>" / "...:ceiling:<roomId>"
(same marker as 08_room-finishes, so both tools recognise each other's elements).

MODIFIES THE MODEL inside one TransactionGroup "AV Hoàn thiện phòng" (one Ctrl+Z).
Never edits or deletes existing elements. Raises Exception with a plain message when
an input is wrong; nothing is changed in that case.
"""
try:
    from pyrevit.api import DB
except ImportError:
    try:
        from pyrevit import DB
    except ImportError:          # offline import tests
        DB = None

FT = 304.8                       # mm per internal foot
SQFT_TO_M2 = 0.09290304
VERSION = "1.7"
MARK = u"agent:roomfinish:"
MIN_PIECE_MM = 50.0   # band pieces shorter than this (between two doors, wall stubs) are left out

# Wall band = a low strip along the room boundary (skirting, 100 mm paint strip...), v1.3.
#   A: a thin wall of a type you pick, `height_mm` high, running along the walls (and columns)
#      of the room at `offset_mm` from the room boundary (wall finish face; + = into the room).
#   C: a thin dotted detail line in the view at the same offset (2D only).
# Never along Room Separation Lines (no wall there). Doors are left free.
BAND_DEFAULTS = {
    "wall": True,          # A: band wall (3D)
    "line": False,         # C: dotted detail line (2D, this view only)
    "wall_type": u"",      # wall type name; "" = first of band_wall_types()
    "height_mm": 100.0,    # band height
    "base_mm": 0.0,        # base offset from the level
    "offset_mm": 0.0,      # from the room boundary: + into the room, - into the wall
    "line_style": u"",     # line style for C; "" = default_line_style()
    "doors": True,         # leave door openings free
    "columns": True,       # also run around columns standing in the room boundary
}
MIN_COVER = 0.10      # a finish under < 10 % of a room's sample points (e.g. a strip under the wall) doesn't count
LEAK_RATIO = 0.5      # a room "leaks" when linked walls shrink it below half its area ...
LEAK_MIN_M2 = 20.0    # ... and by more than 20 m² (P5 1645: 229.94 -> 11.19 m²; a living room cut by a
                      # linked wall, 40.28 -> 25.13 m², is NOT a leak). Draft values: Cần xác nhận lại

DEFAULTS = {
    "lang": "en",               # "en" | "vi": language of notes and errors
    "view_id": 0,               # plan view id; 0 = the active view
    "room_ids": [],             # row keys to do: room id (int or str) or space "S01"; [] = every row that needs something
    "detect_spaces": True,      # also find enclosed spaces without a Room (linked walls counted, all rolled back)
    "min_space_m2": 1.0,        # smaller spaces = shafts / wall gaps, skipped (same as 08_room-finishes)
    "skip_shafts": True,        # leave out spaces that are shafts: no floor slab under them, or a lift family inside
    "cut_stairs": True,         # new finish floors leave out the stair runs + landings (stairs reaching this level)
    "split_lines": [],          # [[x1, y1, x2, y2]] in FEET: extra Room Separation Lines for the search only
    "create": True,             # build missing finishes (False = only label existing ones)
    "label": True,              # place labels
    "type_prefix": u"FA_FF",    # floor types that count as finishes (floor mode); several: "SHT-, FF-"; "auto" = auto_prefix()
    "type": u"",                # finish type for every room without one ("" = none -> not built)
    "types": {},                # {roomId: type name} per room, wins over "type"
    "offset_mm": None,          # floor: height offset from level; ceiling: height. None = per-type value most used in the model
    "offsets": {},              # {roomId: mm} per room, wins over "offset_mm"
    "tag_type": u"",            # "Family : Type" or "Type"; "" = "... Finishes Floor" / "... Finishes Ceiling"
    "leader": "auto",           # "auto": leader only when the label does not fit in its room; "always"; "never"
                                # (True / False = "always" / "never"; P5: 592 of 732 floor finish labels have one)
    "tag_offset_mm": 7.0,       # paper mm: where the label would ideally sit, below the room point (room tag)
    "leader_dx_mm": 8.0,        # paper mm: head right of the leader dot
    "leader_dy_mm": 6.0,        # paper mm: head below the leader dot
    "area_tol": 0.01,           # new finish area vs room area: above this -> "Cần xác nhận lại"
    "band_ids": [],             # row keys that get a wall band; given alone (room_ids []) = band only
    "band": {},                 # band settings, see BAND_DEFAULTS (missing keys = default)
    "seed_id": None,            # element keynote to copy when the view has none of its own (run_many)
    "wall_tag": u"",            # v1.7: wall tag ("Family : Type") for the skirting / wall finish built in this
                                # run (longest piece per room, leader to the wall; floor plans); "" = none
}

TXT = {
    "en": {
        "bad_view": u"The view '%s' is not a floor plan or ceiling plan. Open a plan view and run again.",
        "no_level": u"The view '%s' has no level.",
        "owned": u"'%s' is borrowed by %s; nothing was changed.",
        "no_tag_type": u"No label type found: load a keynote / %s tag family.",
        "tag_missing": u"Label type '%s' not found; used '%s'.",
        "nothing": u"Nothing to do: every chosen room already has a labelled finish, or no type was chosen for the rooms without one.",
        "sk_unplaced": u"not placed or not enclosed (0 m²)",
        "sk_level": u"room is on another level (%s)",
        "sk_point": u"no point inside both the room and the view crop",
        "sk_small": u"space of %.2f m² (under %.1f m²: shaft / wall gap)",
        "space_name": u"space (no room)",
        "n_small": u"%d tiny space(s) under %.1f m² (shafts, wall gaps) left out",
        "leak": u"Room %s %s is %.2f m² in the model but %.2f m² when walls in links count: it leaks through walls that are only in a link. The tool uses the smaller outline; worth fixing in the model (Room Bounding on the link, or room separation lines).",
        "unenclosed": u"Room %s %s is not enclosed in the model; with walls in links it is %.2f m² and that outline is used.",
        "links_counted": u"Walls in these links were counted to find the spaces (only while the tool ran): %s",
        "link_fail": u"link '%s' could not be counted as walls: %s",
        "detect_fail": u"Revit could not search for spaces: %s",
        "split_fail": u"a split line could not be used: %s",
        "st_labelled": u"already labelled",
        "st_finish": u"has a finish",
        "st_none": u"no finish",
        "no_type": u"no type chosen: not built",
        "type_missing": u"type '%s' not found",
        "no_offset": u"no offset / height given for type '%s'",
        "off_capped": u"type '%s': %d mm is above this storey (%d mm high); used %d mm, the most used height of this type that fits",
        "no_offset_fit": u"type '%s': %d mm is above this storey (%d mm high) and no lower height of this type is in the model: give the height",
        "no_keynote": u"type '%s' has no keynote: the label is blank",
        "wall_labelled": u"wall label placed (longest piece, leader to the wall)",
        "wall_blank": u"wall type '%s' has no %s: its label is blank (fill it in the wall type)",
        "no_wall_tag": u"No wall tag type is loaded in this model: skirting / wall finish not labelled.",
        "no_seed_alt": u"Label type '%s' is a keynote, and this model has no hand-placed element keynote to copy (Revit's API can't make one by itself): labels made with '%s' instead.",
        "no_seed": u"No labels placed: Revit's API cannot make an element keynote by itself, the tool copies one already placed by hand (in this view, or one whose element shows here). Place one element keynote by hand in this view and run again, or pick a floor / ceiling tag type.",
        "no_loop": u"room boundary is open or missing",
        "area_diff": u"finish area %.2f m² vs room %.2f m² (%.1f%%) - Cần xác nhận lại",
        "failed": u"failed: %s",
        "made_floor": u"floor %s @ %s mm",
        "made_ceiling": u"ceiling %s @ %s mm",
        "labelled": u"label %s",
        "label_failed": u"label failed: %s",
        "lab_outside": u"label does not fit in the room: placed outside it with a leader",
        "lab_hidden": u"room cut by the view edge (next apartment / area): no label here",
        "lab_crowded": u"no free spot for the label: left at the room point, please move it (Cần xác nhận lại)",
        "place_off": u"Label placement not available (%s): labels use the fixed offset.",
        "band_kind": u"Wall band: choose a band wall, a dotted line, or both.",
        "band_wtype": u"Band wall type '%s' not found.",
        "band_style": u"Line style '%s' not found.",
        "band_none": u"no wall or column along the boundary (only room separation lines / openings): no band",
        "band_offset": u"the boundary could not be offset by %s mm",
        "made_band": u"band wall %s: %d piece(s), %.2f m, %s mm high",
        "made_bandline": u"dotted line: %d piece(s), %.2f m",
        "band_doors": u"%d door opening(s) left free",
        "band_exists": u"already has a band from this tool: a second one was added",
        "band_unjoined": u"%d corner end(s) left unjoined: the band overlaps a real wall there (try a larger offset)",
        "stair_cut": u"stair left out: %.2f m² (%d floor piece(s))",
        "sk_shaft_open": u"shaft: no floor slab here (lift / technical shaft), left out",
        "sk_shaft_lift": u"lift shaft (%s inside), left out",
        "n_shafts": u"%d shaft(s) left out (no floor slab, or a lift inside): %s",
        "g_stair": u"Stair",
        "g_lobby": u"Lift lobby",
        "nothing_view": u"nothing to do in this view (no room matched, or all done already)",
        "no_match": u"%d room(s) without a finish could not be matched (no room at the same spot or with the same name in the reference view): %s",
    },
    "vi": {
        "bad_view": u"Bản vẽ '%s' không phải mặt bằng sàn hoặc mặt bằng trần. Hãy mở một mặt bằng rồi chạy lại.",
        "no_level": u"Bản vẽ '%s' không có cao độ (level).",
        "owned": u"'%s' đang được %s mượn; không có thay đổi nào.",
        "no_tag_type": u"Không có kiểu ghi chú: hãy load family keynote / tag %s.",
        "tag_missing": u"Không thấy kiểu ghi chú '%s'; đã dùng '%s'.",
        "nothing": u"Không có gì để làm: các phòng đã chọn đều có hoàn thiện và đã ghi chú, hoặc chưa chọn kiểu cho phòng chưa có hoàn thiện.",
        "sk_unplaced": u"chưa đặt hoặc chưa khép kín (0 m²)",
        "sk_level": u"phòng thuộc tầng khác (%s)",
        "sk_point": u"không tìm được điểm nằm trong cả phòng lẫn vùng cắt của bản vẽ",
        "sk_small": u"không gian %.2f m² (dưới %.1f m²: hộp kỹ thuật / khe tường)",
        "space_name": u"không gian",
        "n_small": u"%d không gian nhỏ dưới %.1f m² (hộp kỹ thuật, khe tường) được bỏ qua",
        "leak": u"Phòng %s %s rộng %.2f m² trong mô hình nhưng chỉ %.2f m² khi tính tường trong link: phòng bị tràn qua những bức tường chỉ có trong link. Công cụ dùng đường bao nhỏ hơn; nên sửa trong mô hình (bật Room Bounding cho link, hoặc vẽ room separation line).",
        "unenclosed": u"Phòng %s %s chưa khép kín trong mô hình; khi tính tường trong link thì rộng %.2f m² và dùng đường bao đó.",
        "links_counted": u"Tường trong các link này được tính để tìm không gian (chỉ trong lúc chạy): %s",
        "link_fail": u"không tính được tường của link '%s': %s",
        "detect_fail": u"Revit không tìm được không gian: %s",
        "split_fail": u"một đường chia không dùng được: %s",
        "st_labelled": u"đã ghi chú",
        "st_finish": u"đã có hoàn thiện",
        "st_none": u"chưa có hoàn thiện",
        "no_type": u"chưa chọn kiểu: không tạo",
        "type_missing": u"không thấy kiểu '%s'",
        "no_offset": u"chưa nhập offset / cao độ cho kiểu '%s'",
        "off_capped": u"kiểu '%s': %d mm cao hơn tầng này (cao %d mm); dùng %d mm, cao độ hay dùng nhất của kiểu này mà vừa tầng",
        "no_offset_fit": u"kiểu '%s': %d mm cao hơn tầng này (cao %d mm) và mô hình không có cao độ thấp hơn của kiểu này: hãy nhập cao độ",
        "no_keynote": u"kiểu '%s' chưa có keynote: ghi chú sẽ trống",
        "wall_labelled": u"đã ghi chú tường (đoạn dài nhất, đường dẫn tới tường)",
        "wall_blank": u"kiểu tường '%s' chưa có %s: ghi chú sẽ trống (điền vào kiểu tường)",
        "no_wall_tag": u"Mô hình chưa load kiểu tag tường nào: len / hoàn thiện tường không được ghi chú.",
        "no_seed_alt": u"Kiểu ghi chú '%s' là keynote, mà mô hình này chưa có keynote đối tượng đặt tay để sao chép (API của Revit không tự tạo được): đã dùng '%s' thay thế.",
        "no_seed": u"Không đặt ghi chú: API của Revit không tự tạo được keynote theo đối tượng, công cụ sao chép một keynote đã đặt tay (trong bản vẽ này, hoặc keynote có đối tượng hiện trong bản vẽ này). Hãy đặt tay một keynote đối tượng trong bản vẽ này rồi chạy lại, hoặc chọn kiểu tag sàn / trần.",
        "no_loop": u"đường bao phòng hở hoặc không có",
        "area_diff": u"diện tích hoàn thiện %.2f m² so với phòng %.2f m² (%.1f%%) - Cần xác nhận lại",
        "failed": u"lỗi: %s",
        "made_floor": u"sàn %s @ %s mm",
        "made_ceiling": u"trần %s @ %s mm",
        "labelled": u"ghi chú %s",
        "label_failed": u"ghi chú lỗi: %s",
        "lab_outside": u"ghi chú không vừa trong phòng: đặt ra ngoài, có đường dẫn",
        "lab_hidden": u"phòng bị khung bản vẽ cắt (căn hộ / khu bên cạnh): không ghi chú ở đây",
        "lab_crowded": u"không còn chỗ trống cho ghi chú: để tại điểm phòng, hãy dời tay (Cần xác nhận lại)",
        "place_off": u"Không xếp chỗ ghi chú được (%s): ghi chú dùng vị trí cố định.",
        "band_kind": u"Dải chân tường: hãy chọn tường dải, nét chấm, hoặc cả hai.",
        "band_wtype": u"Không thấy kiểu tường dải '%s'.",
        "band_style": u"Không thấy kiểu nét '%s'.",
        "band_none": u"không có tường hoặc cột dọc đường bao (chỉ có room separation line / ô mở): không tạo dải",
        "band_offset": u"không dời được đường bao %s mm",
        "made_band": u"tường dải %s: %d đoạn, %.2f m, cao %s mm",
        "made_bandline": u"nét chấm: %d đoạn, %.2f m",
        "band_doors": u"chừa %d ô cửa đi",
        "band_exists": u"đã có dải do công cụ này tạo: đã thêm một dải nữa",
        "band_unjoined": u"%d đầu góc không nối: dải chồng lên tường thật ở đó (thử tăng khoảng cách)",
        "stair_cut": u"chừa cầu thang: %.2f m² (%d mảnh sàn)",
        "sk_shaft_open": u"hộp thang / hộp kỹ thuật: không có sàn tại tầng này, bỏ qua",
        "sk_shaft_lift": u"hộp thang máy (có %s bên trong), bỏ qua",
        "n_shafts": u"Bỏ qua %d hộp thang / hộp kỹ thuật (không có sàn, hoặc có thang máy bên trong): %s",
        "g_stair": u"Cầu thang",
        "g_lobby": u"Sảnh thang máy",
        "nothing_view": u"không có gì để làm trong bản vẽ này (không khớp phòng nào, hoặc đã làm hết)",
        "no_match": u"%d phòng chưa có hoàn thiện không khớp được (bản vẽ mẫu không có phòng cùng vị trí hoặc cùng tên): %s",
    },
}


def T(lang, key, *args):
    table = TXT.get(lang) or TXT["en"]
    text = table.get(key) or TXT["en"][key]
    return text % args if args else text


def fail(msg):
    raise Exception(msg)


# ===========================================================================
# 1. Small Revit helpers
# ===========================================================================
def eid(x):
    """ElementId from a plain int (works on IronPython and CPython)."""
    from System import Int64
    return DB.ElementId(Int64(int(x)))


def iv(element_id):
    try:
        return int(element_id.Value)
    except AttributeError:
        return int(element_id.IntegerValue)


def nfc(s):
    """Unicode NFC form: P5 type names like 'A_Thạch cao' are stored decomposed (NFD), so
    a name typed or passed in NFC would not match without this."""
    try:
        import unicodedata
        return unicodedata.normalize("NFC", s or u"")
    except Exception:
        return s or u""


def type_name(t):
    p = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
    return p.AsString() if p is not None else u""


def family_name(t):
    p = t.get_Parameter(DB.BuiltInParameter.SYMBOL_FAMILY_NAME_PARAM)
    return p.AsString() if p is not None else u""


def full_type_name(t):
    f = family_name(t)
    return (u"%s : %s" % (f, type_name(t))) if f else type_name(t)


def p_str(el, bip):
    p = el.get_Parameter(bip) if el is not None else None
    if p is None:
        return u""
    return p.AsString() or p.AsValueString() or u""


def p_mm(el, bip):
    p = el.get_Parameter(bip) if el is not None else None
    if p is None or not p.HasValue:
        return None
    return int(round(p.AsDouble() * FT))


def keynote_of(t):
    return p_str(t, DB.BuiltInParameter.KEYNOTE_PARAM) if t is not None else u""


def mode_of(view):
    """'floor' | 'ceiling' | None from the plan view type."""
    if view is None or view.IsTemplate:
        return None
    vt = view.ViewType
    if vt == DB.ViewType.CeilingPlan:
        return "ceiling"
    if vt in (DB.ViewType.FloorPlan, DB.ViewType.EngineeringPlan):
        return "floor"
    return None


def owned_by_other(doc, element_id):
    if not doc.IsWorkshared:
        return None
    try:
        st = DB.WorksharingUtils.GetCheckoutStatus(doc, element_id)
        if st == DB.CheckoutStatus.OwnedByOtherUser:
            info = DB.WorksharingUtils.GetWorksharingTooltipInfo(doc, element_id)
            return info.Owner or u"another user"
    except Exception:
        return None
    return None


def _bic(mode):
    return DB.BuiltInCategory.OST_Floors if mode == "floor" else DB.BuiltInCategory.OST_Ceilings


# ===========================================================================
# 2. Finish types, label types, model defaults (read-only)
# ===========================================================================
def prefixes(prefix):
    """'FA_FF' or 'SHT-, FF-' -> list of name starts (NFC)."""
    return [nfc(p.strip()) for p in (prefix or u"").split(u",") if p.strip()]


def has_prefix(name, prefix):
    pl = prefixes(prefix)
    n = nfc(name)
    for p in pl:
        if n.startswith(p):
            return True
    return False


def auto_prefix(doc, max_mm=100.0):
    """Best guess for the finish floor types of a model: 'FA_FF' (company code) if such types
    exist, else the name starts (up to the first '-' or '_') of the thin floor types in use
    (G19: 'FF-, SHT-'). Read from the model, nothing invented."""
    names = [type_name(t) for t in DB.FilteredElementCollector(doc).OfClass(DB.FloorType)]
    for n in names:
        if n.startswith(u"FA_FF"):
            return u"FA_FF"
    used = set()
    for f in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Floors) \
            .WhereElementIsNotElementType():
        used.add(iv(f.GetTypeId()))
    out = set()
    for t in DB.FilteredElementCollector(doc).OfClass(DB.FloorType):
        if iv(t.Id) not in used:
            continue
        p = t.get_Parameter(DB.BuiltInParameter.FLOOR_ATTR_DEFAULT_THICKNESS_PARAM)
        if p is None or p.AsDouble() * FT > max_mm:
            continue
        n = nfc(type_name(t))
        cut = [i for i in (n.find(u"-"), n.find(u"_")) if i > 0]
        out.add(n[:min(cut) + 1] if cut else n)
    return u", ".join(sorted(out))


def finish_types(doc, mode, prefix=u"FA_FF"):
    """Floor types starting with prefix (all floor types if none does) or all ceiling types,
    sorted by name."""
    cls = DB.FloorType if mode == "floor" else DB.CeilingType
    allt = [t for t in DB.FilteredElementCollector(doc).OfClass(cls)]
    if mode == "floor" and prefix:
        pick = [t for t in allt if has_prefix(type_name(t), prefix)]
        if pick:
            allt = pick
    allt.sort(key=lambda t: type_name(t).lower())
    return allt


def is_autodesk_default(name):
    n = (name or u"").lower()
    return n.startswith(u"generic") or n.startswith(u"compound ceiling") or n.startswith(u"600 x")


def model_values(doc, mode):
    """{type name: {offset/height mm: how many}} of the floors / ceilings in this model (read only)."""
    bip = DB.BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM if mode == "floor" \
        else DB.BuiltInParameter.CEILING_HEIGHTABOVELEVEL_PARAM
    counts = {}
    for e in DB.FilteredElementCollector(doc).OfCategory(_bic(mode)).WhereElementIsNotElementType():
        t = doc.GetElement(e.GetTypeId())
        v = p_mm(e, bip)
        if t is None or v is None:
            continue
        c = counts.setdefault(nfc(type_name(t)), {})
        c[v] = c.get(v, 0) + 1
    return counts


# 2026-11-06 (user: "new ceilings never go above the storey height"; P5 run: Tran betong took +4900 mm
# from TẦNG 1 and the basement ceilings ended above the next level, out of the TRẦN views)
CEIL_TOP_MARGIN_MM = 100.0    # a ceiling stays at least this far under the next level (slab; Cần xác nhận lại)


def _is_story(level):
    try:
        p = level.get_Parameter(DB.BuiltInParameter.LEVEL_IS_BUILDING_STORY)
        return p is None or p.AsInteger() == 1
    except Exception:
        return True


def storey_height_mm(doc, level):
    """mm from `level` up to the next building-story level (all levels when none is marked as one;
    P5 VỈA HÈ sits between HẦM 1 and TẦNG 1). None for the top level or no level."""
    if level is None:
        return None
    lv = list(DB.FilteredElementCollector(doc).OfClass(DB.Level))
    story = [l for l in lv if _is_story(l)] or lv
    z = level.ProjectElevation
    above = [l.ProjectElevation for l in story if l.ProjectElevation > z + 1e-6]
    return (min(above) - z) * FT if above else None


def fit_height(tname, off, mvals, storey):
    """(height mm to use, None | "capped") for a ceiling of type `tname`: `off` when it fits under the
    storey; else the most used height of that type in the model that fits; (None, None) when none does."""
    if storey is None or off is None:
        return off, None
    top = storey - CEIL_TOP_MARGIN_MM
    if float(off) <= top:
        return off, None
    vals = sorted((mvals.get(tname) or {}).items(), key=lambda kv: (-kv[1], -kv[0]))
    for v, n in vals:
        if 0 < v <= top:
            return v, "capped"
    return None, None


def model_defaults(doc, mode):
    """{type name: offset/height mm most used in this model}: read, never invented."""
    counts = model_values(doc, mode)
    out = {}
    for name, c in counts.items():
        best, n = None, -1
        for v, k in c.items():
            if k > n:
                best, n = v, k
        out[name] = best
    return out


def tag_types(doc, mode):
    """Label types usable on this finish: keynote tags + floor / ceiling tags.
    Sorted (v1.7): the type the model ALREADY USES MOST for these finishes first (floor / ceiling
    tags, and the 'Finishes Floor/Ceiling' keynote), e.g. G19: 'AV_Floor Tag : Plan' and
    'M_Ceiling Tag w Height H'; P5: the finishes keynote. Then unused AV_ floor / ceiling tags,
    the finishes keynote, other AV_ types, the rest. (G19 has an unused 'AV_Celling Tag : Plan'
    whose box is 17 mm tall: picking AV_ first chose it.)"""
    own = {"floor": DB.BuiltInCategory.OST_FloorTags, "ceiling": DB.BuiltInCategory.OST_CeilingTags,
           "wall": DB.BuiltInCategory.OST_WallTags}[mode]          # "wall" (v1.7): skirting / wall finish
    cats = [DB.BuiltInCategory.OST_KeynoteTags, own]
    found = []
    for bic in cats:
        for t in DB.FilteredElementCollector(doc).OfCategory(bic).WhereElementIsElementType():
            found.append(t)
    want = {"floor": u"finishes floor", "ceiling": u"finishes ceiling", "wall": u"finishes wall"}[mode]
    counts = {}
    try:
        ok = set(iv(t.Id) for t in found
                 if not is_keynote_type(t) or want in full_type_name(t).lower())
        for tag in DB.FilteredElementCollector(doc).OfClass(DB.IndependentTag):
            k = iv(tag.GetTypeId())
            if k in ok:
                counts[k] = counts.get(k, 0) + 1
    except Exception:
        counts = {}

    def key(t):
        n = full_type_name(t)
        av = n.startswith(u"AV_") or n.startswith(u"AV-")
        used = counts.get(iv(t.Id), 0)
        if mode == "wall":
            # walls: G19's most used wall tag 'AV-Tag-VK-H1' shows NO text on a finish wall; a
            # type named 'Wall Tag' (e.g. 'AV_Wall Tag : 8mm'), then the finishes-wall keynote
            p = _plain(n)
            if u"walltag" in p:
                return (0, 0 if av else 1, -used, n.lower())
            if want in n.lower():
                return (1, 0, -used, n.lower())
            return (2, 0 if av else 1, -used, n.lower())
        if used:
            rank = 0
        elif av and not is_keynote_type(t):
            rank = 1
        elif want in n.lower():
            rank = 2
        else:
            rank = 3 if av else 4
        return (rank, -used, n.lower())
    found.sort(key=key)
    return found


def resolve_tag_type(doc, mode, wanted, lang, notes):
    types = tag_types(doc, mode)
    if not types:
        fail(T(lang, "no_tag_type", mode))
    if wanted:
        w = nfc(wanted)
        for t in types:
            if nfc(full_type_name(t)) == w or nfc(type_name(t)) == w:
                return t
        notes.append(T(lang, "tag_missing", wanted, full_type_name(types[0])))
    return types[0]


def resolve_wall_tag(doc, view, wanted, seed_id, lang, notes):
    """(tag type, keynote seed or None) for skirting / wall finish labels; (None, None) when the
    model has no wall tag at all (a note says so). A keynote with nothing to copy falls back to
    the wall tag the model uses most (same as floors / ceilings)."""
    types = tag_types(doc, "wall")
    if not types:
        notes.append(T(lang, "no_wall_tag"))
        return None, None
    t = None
    w = nfc(wanted or u"")
    for x in types:
        if w and (nfc(full_type_name(x)) == w or nfc(type_name(x)) == w):
            t = x
            break
    if t is None:
        if w:
            notes.append(T(lang, "tag_missing", wanted, full_type_name(types[0])))
        t = types[0]
    seed = None
    if is_keynote_type(t):
        seed = find_keynote_seed(doc, view)
        if seed is None and seed_id:
            try:
                seed = doc.GetElement(eid(seed_id))
            except Exception:
                seed = None
        if seed is None:
            alt = None
            for x in types:
                if not is_keynote_type(x):
                    alt = x
                    break
            if alt is None:
                notes.append(T(lang, "no_seed"))
                return None, None
            notes.append(T(lang, "no_seed_alt", full_type_name(t), full_type_name(alt)))
            t = alt
    return t, seed


# ===========================================================================
# 3. Geometry: room points, finish faces, coverage
# ===========================================================================
def _face_of(doc, ref):
    try:
        return doc.GetElement(ref).GetGeometryObjectFromReference(ref)
    except Exception:
        return None


def finish_faces(doc, el, mode):
    """Top faces of a floor / bottom faces of a ceiling."""
    try:
        refs = DB.HostObjectUtils.GetTopFaces(el) if mode == "floor" else DB.HostObjectUtils.GetBottomFaces(el)
    except Exception:
        return []
    faces = []
    for r in refs:
        f = _face_of(doc, r)
        if f is not None:
            faces.append(f)
    return faces


def sketch_loops(doc, el):
    """Outline loops [(x, y), ...] of a floor / ceiling from its sketch (holes included),
    or None. Robust for sloped / shape-edited floors (WC 'ChongTron' floors in P5)."""
    try:
        sk = doc.GetElement(el.SketchId)
    except Exception:
        sk = None
    if sk is None:
        return None
    loops = []
    try:
        for arr in sk.Profile:
            pts = []
            for c in arr:
                for q in c.Tessellate():
                    pts.append((q.X, q.Y))
            if len(pts) >= 3:
                loops.append(pts)
    except Exception:
        return None
    return loops or None


def covers_loops(loops, x, y):
    """Even-odd over all loops: inside the outer loop and not in a hole."""
    inside = False
    for poly in loops:
        if _pip(x, y, poly):
            inside = not inside
    return inside


def covers(faces, x, y, z):
    """True when the point (x, y) lies over / under one of the faces."""
    p = DB.XYZ(x, y, z)
    for f in faces:
        try:
            r = f.Project(p)
        except Exception:
            r = None
        if r is not None:
            q = r.XYZPoint
            if abs(q.X - x) < 0.01 and abs(q.Y - y) < 0.01:
                return True
    return False


def in_room(room, x, y):
    z = room.Location.Point.Z + 1.0 if room.Location is not None else 1.0
    try:
        return room.IsPointInRoom(DB.XYZ(x, y, z))
    except Exception:
        return False


def _pip(x, y, poly):
    """Point in polygon (list of (x, y)), even-odd rule."""
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y):
            xc = xi + (y - yi) * (xj - xi) / (yj - yi)
            if x < xc:
                inside = not inside
        j = i
    return inside


def crop_test(view):
    """Returns (test(x, y) -> bool, (x0, y0, x1, y1) model bbox of the crop or None).
    Shaped crops (e.g. Callout căn hộ views) are tested with their outline."""
    try:
        if not view.CropBoxActive:
            return (lambda x, y: True), None
    except Exception:
        return (lambda x, y: True), None
    poly = None
    try:
        mgr = view.GetCropRegionShapeManager()
        if mgr.ShapeSet:
            loops = list(mgr.GetCropShape())
            if loops:
                poly = []
                for c in loops[0]:
                    for q in c.Tessellate():
                        poly.append((q.X, q.Y))
    except Exception:
        poly = None
    if poly:
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        return (lambda x, y: _pip(x, y, poly)), (min(xs), min(ys), max(xs), max(ys))
    bb = view.CropBox
    tr = bb.Transform
    inv = tr.Inverse
    lo, hi = bb.Min, bb.Max
    # plain numbers (v1.7): a .NET OfPoint per test cost ~1 ms (2.5 s for 15 rooms in G19)
    bx, by, o = inv.BasisX, inv.BasisY, inv.Origin
    ax, ay, ox = bx.X, by.X, o.X
    cx, cy, oy = bx.Y, by.Y, o.Y
    lx, ly, hx, hy = lo.X, lo.Y, hi.X, hi.Y

    def test(x, y):
        px = ax * x + ay * y + ox
        py = cx * x + cy * y + oy
        return lx <= px <= hx and ly <= py <= hy
    corners = [tr.OfPoint(DB.XYZ(a, b, 0.0)) for a in (lo.X, hi.X) for b in (lo.Y, hi.Y)]
    xs = [c.X for c in corners]
    ys = [c.Y for c in corners]
    return test, (min(xs), min(ys), max(xs), max(ys))


def crop_outline(view):
    """The view boundary as [(x, y)] in model feet: the crop shape when it was edited, else the
    4 corners of the crop box (rotated crops included); None when the crop is off. Used by the
    window map so the preview shows exactly what the view shows."""
    try:
        if not view.CropBoxActive:
            return None
    except Exception:
        return None
    try:
        mgr = view.GetCropRegionShapeManager()
        if mgr.ShapeSet:
            for lp in mgr.GetCropShape():
                pts = []
                for c in lp:
                    q = list(c.Tessellate())
                    for p in q[:-1]:
                        pts.append((p.X, p.Y))
                if len(pts) >= 3:
                    return pts
    except Exception:
        pass
    bb = view.CropBox
    tr = bb.Transform
    lo, hi = bb.Min, bb.Max
    pts = []
    for (a, b) in ((lo.X, lo.Y), (hi.X, lo.Y), (hi.X, hi.Y), (lo.X, hi.Y)):
        p = tr.OfPoint(DB.XYZ(a, b, 0.0))
        pts.append((p.X, p.Y))
    return pts


def room_point(room, in_crop=None, crop_box=None):
    """A point inside the room (and inside the view crop): its location point (where the
    room tag sits); else a point 300 mm inside the middle of its longest boundary segment;
    else (room partly outside the crop) the inside point nearest the middle of the visible part."""
    ok = in_crop or (lambda x, y: True)
    loc = room.Location
    if loc is not None:
        p = loc.Point
        if in_room(room, p.X, p.Y) and ok(p.X, p.Y):
            return (p.X, p.Y)
    opts = DB.SpatialElementBoundaryOptions()
    best, blen = None, 0.0
    for segs in room.GetBoundarySegments(opts) or []:
        for s in segs:
            c = s.GetCurve()
            if c.Length > blen:
                best, blen = c, c.Length
    if best is not None:
        mid = best.Evaluate(0.5, True)
        d = best.ComputeDerivatives(0.5, True).BasisX.Normalize()
        for sgn in (1.0, -1.0):
            x = mid.X - sgn * d.Y * (300.0 / FT)
            y = mid.Y + sgn * d.X * (300.0 / FT)
            if in_room(room, x, y) and ok(x, y):
                return (x, y)
    # grid search over the visible part of the room's box
    bb = room.get_BoundingBox(None)
    if bb is None:
        return None
    x0, y0, x1, y1 = bb.Min.X, bb.Min.Y, bb.Max.X, bb.Max.Y
    if crop_box is not None:
        x0, y0 = max(x0, crop_box[0]), max(y0, crop_box[1])
        x1, y1 = min(x1, crop_box[2]), min(y1, crop_box[3])
        if x0 >= x1 or y0 >= y1:
            return None
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    n = 12
    found, fd = None, None
    for i in range(n + 1):
        for j in range(n + 1):
            x = x0 + (x1 - x0) * (i + 0.5) / (n + 1)
            y = y0 + (y1 - y0) * (j + 0.5) / (n + 1)
            if ok(x, y) and in_room(room, x, y):
                d = (x - cx) ** 2 + (y - cy) ** 2
                if fd is None or d < fd:
                    found, fd = (x, y), d
    return found


def _elem_kind(el):
    """'wall' | 'column' | 'sep' (room separation line) | 'other' for a boundary element."""
    if el is None or el.Category is None:
        return "other"
    c = iv(el.Category.Id)
    if c == int(DB.BuiltInCategory.OST_Walls):
        try:
            if el.WallType.Kind == DB.WallKind.Curtain:
                return "other"
        except Exception:
            pass
        return "wall"
    if c == int(DB.BuiltInCategory.OST_Columns) or c == int(DB.BuiltInCategory.OST_StructuralColumns):
        return "column"
    if c == int(DB.BuiltInCategory.OST_RoomSeparationLines):
        return "sep"
    return "other"


def _seg_kind(doc, seg, cache):
    """Kind of the element behind a boundary segment, walls / columns in links included."""
    try:
        key = (iv(seg.ElementId), iv(seg.LinkElementId))
    except Exception:
        return "other"
    if key in cache:
        return cache[key]
    kind = "other"
    try:
        el = doc.GetElement(seg.ElementId)
        if el is not None and key[1] > 0 and isinstance(el, DB.RevitLinkInstance):
            ld = el.GetLinkDocument()
            el = ld.GetElement(seg.LinkElementId) if ld is not None else None
        kind = _elem_kind(el)
    except Exception:
        kind = "other"
    cache[key] = kind
    return kind


def room_loops(room, opts=None, kinds=None, cache=None):
    """Closed CurveLoops (python list) of the room boundary at the wall finish face (outer +
    holes), or None. Same method as 08_room-finishes/02_build_finishes.py. The curves are
    geometry copies, so they stay usable after a temporary transaction is rolled back.
    kinds: a list that gets, per loop, the kind of each curve ('wall', 'column', 'sep', 'other')."""
    if opts is None:
        opts = DB.SpatialElementBoundaryOptions()
        opts.SpatialElementBoundaryLocation = DB.SpatialElementBoundaryLocation.Finish
    if cache is None:
        cache = {}
    loops = []
    try:
        segs = room.GetBoundarySegments(opts) or []
    except Exception:
        return None
    for seg_list in segs:
        seg_list = list(seg_list)
        if kinds is not None:
            k = []
            for seg in seg_list:
                k.append(_seg_kind(room.Document, seg, cache))
            kinds.append(k)
        curves = _close_gaps([seg.GetCurve() for seg in seg_list])
        if curves is None:
            return None
        loop = DB.CurveLoop()
        try:
            for c in curves:
                loop.Append(c)
        except Exception:
            return None
        if loop.IsOpen():
            return None
        loops.append(loop)
    return loops or None


GAP_MM = 5.0     # boundary pieces that miss each other by less than this are joined


def _close_gaps(curves, tol_mm=GAP_MM):
    """Finish-face boundaries can miss by a fraction of a mm where a Room Separation Line meets
    a wall face (P5 fire escape lobby, 0.4 mm next to a linked wall), which leaves the loop open.
    Join such gaps by stretching the straight piece on either side; anything larger than
    tol_mm is left alone (None = can't be closed)."""
    n = len(curves)
    if n < 2:
        return curves
    tol = tol_mm / FT
    out = list(curves)
    for i in range(n):
        a = out[i]
        b = out[(i + 1) % n]
        pa, pb = a.GetEndPoint(1), b.GetEndPoint(0)
        d = pa.DistanceTo(pb)
        if d < 1e-9:
            continue
        if d > tol:
            return None
        try:
            if isinstance(b, DB.Line):          # move b's start onto a's end
                out[(i + 1) % n] = DB.Line.CreateBound(pa, b.GetEndPoint(1))
            elif isinstance(a, DB.Line):        # else move a's end onto b's start
                out[i] = DB.Line.CreateBound(a.GetEndPoint(0), pb)
            else:
                return None
        except Exception:
            return None
    return out


def curve_list(loops):
    from System.Collections.Generic import List
    out = List[DB.CurveLoop]()
    for lp in loops:
        out.Add(lp)
    return out


# ===========================================================================
# 4. Scan (read-only)
# ===========================================================================
def _finish_candidates(doc, level, mode, prefix):
    """[(element, type, bbox, faces-lazy)] of finishes on this level."""
    out = []
    for e in DB.FilteredElementCollector(doc).OfCategory(_bic(mode)).WhereElementIsNotElementType():
        try:
            if e.LevelId != level.Id:
                continue
        except Exception:
            continue
        t = doc.GetElement(e.GetTypeId())
        if t is None:
            continue
        if mode == "floor" and prefix and not has_prefix(type_name(t), prefix):
            continue
        bb = e.get_BoundingBox(None)
        if bb is None:
            continue
        out.append({"el": e, "type": t, "bb": bb, "faces": None, "loops": None})
    out.extend(_linked_finish_candidates(doc, level, mode, prefix))
    return out


LINK_LEVEL_TOL_MM = 300.0    # a linked level counts as this level when within this height


def _linked_finish_candidates(doc, level, mode, prefix):
    """Finishes of the same kind in every loaded link, on the link level at this level's height
    (P4: the floors and their FA_FF finishes are all in links, the open model is only the site;
    without these the tool would build a second finish over the linked one). Each candidate
    keeps its link: "li" (RevitLinkInstance), "ldoc", "inv" (host -> link transform); "bb" is
    the box in HOST coordinates. Links whose instance is hidden are read too (Cần xác nhận lại)."""
    out = []
    try:
        lz = level.ProjectElevation
    except Exception:
        lz = level.Elevation
    tol = LINK_LEVEL_TOL_MM / FT
    for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        try:
            ld = li.GetLinkDocument()
            tr = li.GetTotalTransform()
        except Exception:
            continue
        if ld is None:
            continue
        ok_levels = set()
        for lv in DB.FilteredElementCollector(ld).OfClass(DB.Level):
            try:
                if abs(lv.ProjectElevation + tr.Origin.Z - lz) <= tol:
                    ok_levels.add(iv(lv.Id))
            except Exception:
                continue
        if not ok_levels:
            continue
        inv = tr.Inverse
        for e in DB.FilteredElementCollector(ld).OfCategory(_bic(mode)).WhereElementIsNotElementType():
            try:
                if iv(e.LevelId) not in ok_levels:
                    continue
            except Exception:
                continue
            t = ld.GetElement(e.GetTypeId())
            if t is None:
                continue
            if mode == "floor" and prefix and not has_prefix(type_name(t), prefix):
                continue
            lb = e.get_BoundingBox(None)
            if lb is None:
                continue
            pts = [tr.OfPoint(DB.XYZ(a, b, c)) for a in (lb.Min.X, lb.Max.X)
                   for b in (lb.Min.Y, lb.Max.Y) for c in (lb.Min.Z, lb.Max.Z)]
            bb = DB.BoundingBoxXYZ()
            bb.Min = DB.XYZ(min([p.X for p in pts]), min([p.Y for p in pts]), min([p.Z for p in pts]))
            bb.Max = DB.XYZ(max([p.X for p in pts]), max([p.Y for p in pts]), max([p.Z for p in pts]))
            out.append({"el": e, "type": t, "bb": bb, "faces": None, "loops": None,
                        "li": li, "ldoc": ld, "inv": inv})
    return out


def cand_id(c):
    """Finish id of a candidate: the element id (int) for the open model, 'link id:element id'
    (text) for a finish in a link."""
    if c.get("li") is not None:
        return u"%d:%d" % (iv(c["li"].Id), iv(c["el"].Id))
    return iv(c["el"].Id)


def _link_name(c):
    """Name of the link a candidate comes from ('' for the open model), for the window."""
    if c.get("li") is None:
        return u""
    try:
        return c["ldoc"].Title
    except Exception:
        return u"link"


def finish_ref(doc, finish_id):
    """(element, Reference to tag) for a finish id from cand_id(); a linked finish is tagged
    through its link (Reference.CreateLinkReference)."""
    if isinstance(finish_id, (str, type(u""))) and u":" in finish_id:
        a, b = finish_id.split(u":", 1)
        li = doc.GetElement(eid(a))
        ld = li.GetLinkDocument() if li is not None else None
        el = ld.GetElement(eid(b)) if ld is not None else None
        if el is None:
            raise Exception("linked finish %s not found" % finish_id)
        return el, DB.Reference(el).CreateLinkReference(li)
    el = doc.GetElement(eid(finish_id))
    return el, DB.Reference(el)


def _hit(doc, cands, mode, x, y, z):
    """The first finish candidate covering (x, y), or None (linked ones tested in their own
    coordinates)."""
    for c in cands:
        bb = c["bb"]
        if not (bb.Min.X - 0.01 <= x <= bb.Max.X + 0.01 and bb.Min.Y - 0.01 <= y <= bb.Max.Y + 0.01):
            continue
        d, px, py, pz = doc, x, y, z
        if c.get("inv") is not None:
            q = c["inv"].OfPoint(DB.XYZ(x, y, z))
            d, px, py, pz = c["ldoc"], q.X, q.Y, q.Z
        if c["loops"] is None:
            c["loops"] = sketch_loops(d, c["el"]) or False
        if c["loops"]:
            if covers_loops(c["loops"], px, py):
                return c
            continue
        if c["faces"] is None:
            c["faces"] = finish_faces(d, c["el"], mode)
        if covers(c["faces"], px, py, pz):
            return c
    return None


def _cands_near(cands, room):
    bb = room.get_BoundingBox(None)
    if bb is None:
        return cands
    out = []
    for c in cands:
        b = c["bb"]
        if b.Max.X < bb.Min.X or b.Min.X > bb.Max.X or b.Max.Y < bb.Min.Y or b.Min.Y > bb.Max.Y:
            continue
        out.append(c)
    return out


def room_samples(room, n=6):
    """Up to (n+1)^2 grid points inside the room (for finishes that don't cover the room point)."""
    bb = room.get_BoundingBox(None)
    if bb is None:
        return []
    x0, y0, x1, y1 = bb.Min.X, bb.Min.Y, bb.Max.X, bb.Max.Y
    pts = []
    for i in range(n + 1):
        for j in range(n + 1):
            x = x0 + (x1 - x0) * (i + 0.5) / (n + 1)
            y = y0 + (y1 - y0) * (j + 0.5) / (n + 1)
            if in_room(room, x, y):
                pts.append((x, y))
    return pts


def _labels_in_view(doc, view):
    """{element id int: [(x, y), ...]} heads and free leader ends of tags in the view."""
    out = {}
    try:
        import av_autodim as _AD
        tags = _AD.owned_by_view(doc, view, DB.IndependentTag)     # no visibility pass in a run
    except Exception:
        tags = DB.FilteredElementCollector(doc, view.Id).OfClass(DB.IndependentTag)
    for tag in tags:
        try:
            ids = list(tag.GetTaggedLocalElementIds())
        except Exception:
            continue
        pts = []
        try:
            h = tag.TagHeadPosition
            pts.append((h.X, h.Y))
        except Exception:
            pass
        try:
            if tag.HasLeader and tag.LeaderEndCondition == DB.LeaderEndCondition.Free:
                for r in tag.GetTaggedReferences():
                    q = tag.GetLeaderEnd(r)
                    pts.append((q.X, q.Y))
        except Exception:
            pass
        for i in ids:
            out.setdefault(iv(i), []).extend(pts)
        # tags of elements in a link: key 'link id:element id' (same as cand_id)
        try:
            for le in tag.GetTaggedElementIds():
                if le.LinkInstanceId is not None and iv(le.LinkInstanceId) > 0:
                    out.setdefault(u"%d:%d" % (iv(le.LinkInstanceId), iv(le.LinkedElementId)),
                                   []).extend(pts)
        except Exception:
            pass
    return out


def _view_phase_id(view):
    p = view.get_Parameter(DB.BuiltInParameter.VIEW_PHASE)
    return p.AsElementId() if p is not None else None


def _set_links_bounding(doc, notes, lang):
    """Inside a temporary transaction: make every link type Room Bounding so walls in linked
    models (P5: the core's concrete walls are in the structural link) enclose spaces."""
    names = []
    for lt in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkType):
        p = lt.get_Parameter(DB.BuiltInParameter.WALL_ATTR_ROOM_BOUNDING)
        if p is None or p.IsReadOnly:
            continue
        try:
            if p.AsInteger() != 1:
                p.Set(1)
            names.append(type_name(lt) or lt.Name)
        except Exception as e:
            notes.append(T(lang, "link_fail", type_name(lt) or u"?", u"%s" % e))
    return names


def _outline_xy(loops):
    """Outer loop of CurveLoops as [(x, y)] in feet, for the window map."""
    pts = []
    for lp in loops[:1]:
        for c in lp:
            q = list(c.Tessellate())
            for p in q[:-1]:
                pts.append((p.X, p.Y))
    return pts


def scan(doc, view, lang="en", prefix=u"FA_FF", detect=True, min_space_m2=1.0, split_lines=None,
         skip_shafts=True):
    """split_lines: [(x1, y1, x2, y2)] in feet, drawn by the user on the map. They act as Room
    Separation Lines in the temporary search only (rolled back with it).
    skip_shafts: spaces without a Room that are shafts (see find_shafts) are left out."""
    return _scan(doc, view, lang, prefix, detect, min_space_m2, split_lines, skip_shafts)


def _scan(doc, view, lang, prefix, detect, min_space_m2, split_lines, skip_shafts=True):
    if (prefix or u"").strip().lower() == u"auto":
        prefix = auto_prefix(doc)
    """Rooms of the view with their finish and label state. Returns
    {"mode", "view", "view_id", "level", "scale", "rows": [...], "skipped": [...],
     "spaces": n, "links": [...], "notes": [...], "crop": (x0, y0, x1, y1) or None}.
    Row: key, id, space, number, name, area_m2, x, y, z (ft), loops (CurveLoops, finish face),
    outline [(x, y)], finish_id, finish_type, keynote, labelled, cover_pct, status.

    detect=True: inside a transaction that is ALWAYS rolled back, linked walls are made room
    bounding and Revit places temporary rooms in every empty enclosed loop of the level (like
    Place Rooms Automatically). Those become spaces S01, S02... (no Room element is kept), and
    real rooms are measured in that state too (a room leaking through a core whose walls are in
    a link gets its true outline). Spaces under min_space_m2 (shafts, wall gaps) are skipped."""
    mode = mode_of(view)
    if mode is None:
        fail(T(lang, "bad_view", view.Name if view is not None else u"?"))
    level = view.GenLevel
    if level is None:
        fail(T(lang, "no_level", view.Name))
    notes, links = [], []
    existing = set(iv(r.Id) for r in DB.FilteredElementCollector(doc)
                   .OfCategory(DB.BuiltInCategory.OST_Rooms).WhereElementIsNotElementType())
    warn = []         # model problems found (leaking / not enclosed rooms): shown in the window
    # pass 1: the model as it is (real rooms, their own outlines)
    areas = {}
    rows, skipped, labels, crop_box = _scan_rooms(doc, view, level, mode, lang, prefix, existing,
                                                  min_space_m2, notes, links, areas)
    if detect:
        # pass 2: linked walls counted + temporary rooms in every empty loop (rolled back)
        t_areas = {}
        t_rows, t_skipped, labels2, _c = _scan_temp(doc, view, level, mode, lang, prefix, existing,
                                                    min_space_m2, notes, links, t_areas, split_lines)
        # real rooms crossed by a split line take the split outline (like a leak)
        cut = set()
        for r in rows:
            for ln in split_lines or []:
                if line_cuts(r.get("polys"), ln):
                    cut.add(r["id"])
                    break
        rows, skipped = _merge(rows, skipped, t_rows, t_skipped, lang, warn, areas, t_areas, cut)
        if links:
            notes.append(T(lang, "links_counted", u", ".join(sorted(set(links)))))
    rows, n_sp = _finish_scan(rows, skipped, labels, lang)
    bands = existing_bands(doc, level)
    for r in rows:
        r["band"] = r["key"] in bands
    shafts, shaft_rows = [], []
    if skip_shafts:
        # after numbering, so the other spaces keep the numbers they had before (S06 stays S06)
        found = find_shafts(doc, rows)
        keep = []
        for r in rows:
            why = found.get(r["key"])
            if why is None:
                keep.append(r)
                continue
            shafts.append(r["number"])
            base = {"id": r["id"], "number": r["number"], "name": r["name"], "space": True}
            if why == "open":
                sk = dict(base, key="sk_shaft_open", args=[], reason=T(lang, "sk_shaft_open"))
            else:
                sk = dict(base, key="sk_shaft_lift", args=[why], reason=T(lang, "sk_shaft_lift", why))
            skipped.append(sk)
            # kept for the window map: drawn grey with an X, not in the list
            shaft_rows.append(dict(sk, outline=r.get("outline") or [], x=r["x"], y=r["y"],
                                   area_m2=r["area_m2"]))
        rows = keep
        n_sp -= len(shafts)
        if shafts:
            notes.append(T(lang, "n_shafts", len(shafts), u", ".join(shafts)))
    # auto names for spaces without a Room (stair / lift lobby / linked room): only a
    # suggestion for the "name for rules" column; never stops the scan
    try:
        guess_names(doc, rows, shaft_rows)
    except Exception:
        pass
    return {"mode": mode, "view": view.Name, "view_id": iv(view.Id), "level": level.Name,
            "level_id": iv(level.Id), "scale": view.Scale, "rows": rows, "skipped": skipped,
            "spaces": n_sp, "links": links, "notes": notes, "warn": warn, "crop": crop_box,
            "prefix": prefix, "shafts": shafts, "shaft_rows": shaft_rows,
            "crop_poly": crop_outline(view)}


# ---- shafts: spaces without a Room that are lift / technical shafts -------------
SHAFT_MAX_COVER = 0.10      # floor slab under less than 10 % of the space = open shaft
LIFT_WORDS = (u"thangmay", u"elevator", u"lift")


def _plain(s):
    """'AV_ThangMáyRác' -> 'avthangmayrac': no accents, no spaces / signs, lower case."""
    import unicodedata
    s = unicodedata.normalize("NFD", s or u"").replace(u"đ", u"d").replace(u"Đ", u"D")
    out = []
    for ch in s:
        if unicodedata.combining(ch):
            continue
        if ch.isalnum():
            out.append(ch.lower())
    return u"".join(out)


def _is_lift(e):
    try:
        name = e.Symbol.FamilyName + u" " + e.Name
    except Exception:
        return False
    p = _plain(name)
    for w in LIFT_WORDS:
        if w in p:
            return True
    return False


def _sources(doc):
    """(document, transform to host or None) for the host and every loaded link."""
    out = [(doc, None)]
    for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        ld = li.GetLinkDocument()
        if ld is not None:
            out.append((ld, li.GetTotalTransform()))
    return out


def _box_filter(x0, y0, x1, y1, z0, z1, tr):
    lo, hi = DB.XYZ(x0, y0, z0), DB.XYZ(x1, y1, z1)
    if tr is not None:
        inv = tr.Inverse
        pts = []
        for a in (x0, x1):
            for b in (y0, y1):
                for c in (z0, z1):
                    pts.append(inv.OfPoint(DB.XYZ(a, b, c)))
        lo = DB.XYZ(min([p.X for p in pts]), min([p.Y for p in pts]), min([p.Z for p in pts]))
        hi = DB.XYZ(max([p.X for p in pts]), max([p.Y for p in pts]), max([p.Z for p in pts]))
    return DB.BoundingBoxIntersectsFilter(DB.Outline(lo, hi))


def find_shafts(doc, rows):
    """{row key: 'open' | lift family name} for spaces without a Room that are shafts:
      - a LIFT family whose 3D box centre lies inside (family / type name with 'thang máy',
        'elevator' or 'lift', host or link; the insertion point is NOT used, it sits at the door
        in the lobby), or
      - NO FLOOR SLAB under it at this level (any floor, host or link, top within -1500..+300 mm
        of the level, under < 10 % of 5 x 5 sample points; P5 'Loi thang 1': the 3 lift shafts
        and 3 small technical shafts = 0 %, every room 97-100 %, the stair 42 %).
    Real rooms are never treated as shafts (they were placed on purpose)."""
    cand = [r for r in rows if r.get("space") and r.get("polys")]
    if not cand:
        return {}
    z = cand[0]["z"]
    xs, ys = [], []
    for r in cand:
        for poly in r["polys"]:
            for (x, y) in poly:
                xs.append(x)
                ys.append(y)
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    floors, lifts = [], []
    for d, tr in _sources(doc):
        f = _box_filter(x0, y0, x1, y1, z - 1500.0 / FT, z + 300.0 / FT, tr)
        for e in DB.FilteredElementCollector(d).OfCategory(DB.BuiltInCategory.OST_Floors) \
                .WhereElementIsNotElementType().WherePasses(f):
            lp = sketch_loops(d, e)
            bb = e.get_BoundingBox(None)
            if not lp or bb is None:
                continue
            corners = []
            for a in (bb.Min.X, bb.Max.X):
                for b in (bb.Min.Y, bb.Max.Y):
                    q = DB.XYZ(a, b, bb.Min.Z)
                    q = q if tr is None else tr.OfPoint(q)
                    corners.append((q.X, q.Y))
            box = (min([c[0] for c in corners]), min([c[1] for c in corners]),
                   max([c[0] for c in corners]), max([c[1] for c in corners]))
            floors.append((tr.Inverse if tr is not None else None, lp, box))
        f = _box_filter(x0, y0, x1, y1, z - 1500.0 / FT, z + 1500.0 / FT, tr)
        for e in DB.FilteredElementCollector(d).OfClass(DB.FamilyInstance).WherePasses(f):
            if not _is_lift(e):
                continue
            # centre of the lift's 3D box, NOT its insertion point: P5 lift families are inserted
            # from the door side, so the insertion point lies in the lobby in front of the shaft
            # (user report 2026-10-28: lobbies S09 / S13 were crossed out as shafts)
            bb = e.get_BoundingBox(None)
            if bb is None:
                continue
            p = (bb.Min + bb.Max) * 0.5
            p = p if tr is None else tr.OfPoint(p)
            p = DB.XYZ(p.X, p.Y, (tr.OfPoint(bb.Min).Z if tr is not None else bb.Min.Z))
            if abs(p.Z - z) <= 1500.0 / FT:
                lifts.append((p.X, p.Y, e.Symbol.FamilyName))
    out = {}
    for r in cand:
        hit = None
        for (lx, ly, name) in lifts:
            if covers_loops(r["polys"], lx, ly):
                hit = name
                break
        if hit is not None:
            out[r["key"]] = hit
            continue
        rx, ry = [], []
        for (x, y) in r["polys"][0]:
            rx.append(x)
            ry.append(y)
        bx0, by0, bx1, by1 = min(rx), min(ry), max(rx), max(ry)
        near = []
        for fl in floors:
            b = fl[2]
            if not (b[2] < bx0 or b[0] > bx1 or b[3] < by0 or b[1] > by1):
                near.append(fl)
        n = 5
        pts = covered = 0
        for i in range(n):
            for j in range(n):
                x = bx0 + (bx1 - bx0) * (i + 0.5) / n
                y = by0 + (by1 - by0) * (j + 0.5) / n
                if not covers_loops(r["polys"], x, y):
                    continue
                pts += 1
                for (inv, lp, b) in near:
                    q = DB.XYZ(x, y, z) if inv is None else inv.OfPoint(DB.XYZ(x, y, z))
                    if covers_loops(lp, q.X, q.Y):
                        covered += 1
                        break
        if pts and float(covered) / pts < SHAFT_MAX_COVER:
            out[r["key"]] = "open"
    # v1.7: no slab is not enough when the model has no slabs there at all (G19 TẦNG 3 core: no
    # floor under the stair hall and the electrical room in any model; both were dropped as shafts,
    # user report 2026-11-03). A no-slab space with a door (not a lift door) in its boundary, or a
    # stair standing in it, is a room you walk into: kept.
    opens = [r for r in cand if out.get(r["key"]) == "open"]
    if opens:
        try:
            doors = _plain_doors(doc, z)
        except Exception:
            doors = []
        try:
            stairs = stair_footprints(doc, z)
        except Exception:
            stairs = []
        for r in opens:
            if _door_on(r["polys"], doors) or _stair_in(r["polys"], stairs):
                out.pop(r["key"], None)
    return out


SHAFT_DOOR_MM = 450.0    # a door point (wall centre) this close to a space's outline is a door into it


def _plain_doors(doc, z, z_tol_mm=1500.0):
    """[(x, y)] host-plan points of the doors (host + links) near height z that are not lift doors."""
    out = []
    for d, tr in _sources(doc):
        for e in DB.FilteredElementCollector(d).OfCategory(DB.BuiltInCategory.OST_Doors) \
                .WhereElementIsNotElementType():
            loc = e.Location
            if not isinstance(loc, DB.LocationPoint) or _is_lift(e):
                continue
            p = loc.Point if tr is None else tr.OfPoint(loc.Point)
            if abs(p.Z - z) <= z_tol_mm / FT:
                out.append((p.X, p.Y))
    return out


def _seg_dist(px, py, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 <= 0 else max(0.0, min(1.0, ((px - a[0]) * dx + (py - a[1]) * dy) / L2))
    qx, qy = a[0] + t * dx, a[1] + t * dy
    return ((px - qx) ** 2 + (py - qy) ** 2) ** 0.5


def _door_on(polys, doors, tol_mm=SHAFT_DOOR_MM):
    tol = tol_mm / FT
    xs = [p[0] for poly in polys for p in poly]
    ys = [p[1] for poly in polys for p in poly]
    if not xs:
        return False
    x0, y0, x1, y1 = min(xs) - tol, min(ys) - tol, max(xs) + tol, max(ys) + tol
    for (px, py) in doors:
        if not (x0 <= px <= x1 and y0 <= py <= y1):
            continue
        for poly in polys:
            n = len(poly)
            for i in range(n):
                if _seg_dist(px, py, poly[i], poly[(i + 1) % n]) <= tol:
                    return True
    return False


def _stair_in(polys, stairs):
    for loop, box in stairs:
        cx, cy = (box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0
        if covers_loops(polys, cx, cy):
            return True
    return False


def _add_split_lines(doc, view, level, lines, notes, lang):
    """Inside the temporary transaction: the user's split lines as Room Separation Lines.
    lines: [(x1, y1, x2, y2)] in feet (model plan coordinates)."""
    if not lines:
        return 0
    z = level.Elevation
    sp = DB.SketchPlane.Create(doc, DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, DB.XYZ(0, 0, z)))
    n = 0
    for (x1, y1, x2, y2) in lines:
        if ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5 < 50.0 / FT:   # shorter than 50 mm: ignore
            continue
        arr = DB.CurveArray()
        arr.Append(DB.Line.CreateBound(DB.XYZ(x1, y1, z), DB.XYZ(x2, y2, z)))
        try:
            doc.Create.NewRoomBoundaryLines(sp, arr, view)
            n += 1
        except Exception as e:
            notes.append(T(lang, "split_fail", u"%s" % e))
    return n


def _seg_cross(a, b, c, d):
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    return (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0)


def line_cuts(polys, line):
    """True when a split line (x1, y1, x2, y2) crosses one of the outline loops."""
    a, b = (line[0], line[1]), (line[2], line[3])
    for poly in polys or []:
        n = len(poly)
        for i in range(n):
            if _seg_cross(a, b, poly[i], poly[(i + 1) % n]):
                return True
    return False


def _scan_temp(doc, view, level, mode, lang, prefix, existing, min_space_m2, notes, links, areas,
               split_lines=None):
    tx = DB.Transaction(doc, u"TEMP AV spaces (rolled back)")
    sw = _warning_swallower([])
    if sw is not None:
        opts = tx.GetFailureHandlingOptions()
        opts.SetFailuresPreprocessor(sw)
        tx.SetFailureHandlingOptions(opts)
    tx.Start()
    try:
        links.extend(_set_links_bounding(doc, notes, lang))
        _add_split_lines(doc, view, level, split_lines, notes, lang)
        doc.Regenerate()
        phase = doc.GetElement(_view_phase_id(view))
        try:
            doc.Create.NewRooms2(level, phase)
        except Exception as e:
            notes.append(T(lang, "detect_fail", u"%s" % e))
        doc.Regenerate()
        return _scan_rooms(doc, view, level, mode, lang, prefix, existing, min_space_m2, notes, links, areas)
    finally:
        if tx.HasStarted() and not tx.HasEnded():
            tx.RollBack()      # the temporary rooms and link settings are discarded


def _scan_rooms(doc, view, level, mode, lang, prefix, existing, min_space_m2, notes, links, areas=None):
    """areas: dict filled with {room id: m²} for EVERY real room of the level and phase,
    in or out of the view (used to spot rooms that leak)."""
    cands = _finish_candidates(doc, level, mode, prefix)
    labels = _labels_in_view(doc, view)
    in_crop, crop_box = crop_test(view)
    phase_id = _view_phase_id(view)
    bopts = DB.SpatialElementBoundaryOptions()
    bopts.SpatialElementBoundaryLocation = DB.SpatialElementBoundaryLocation.Finish
    kcache = {}           # boundary element kinds, per scan (temporary ids are not reused across scans)
    rows, skipped, spaces = [], [], []
    for room in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms) \
            .WhereElementIsNotElementType():
        if room.LevelId != level.Id:
            continue
        rp = room.get_Parameter(DB.BuiltInParameter.ROOM_PHASE)
        if phase_id is not None and rp is not None and rp.AsElementId() != phase_id:
            continue
        if areas is not None and iv(room.Id) in existing:
            areas[iv(room.Id)] = room.Area * SQFT_TO_M2
        if crop_box is not None:      # quick reject: box nowhere near the crop (most of the level)
            bb = room.get_BoundingBox(None)
            if bb is None or bb.Max.X < crop_box[0] or bb.Min.X > crop_box[2] or \
                    bb.Max.Y < crop_box[1] or bb.Min.Y > crop_box[3]:
                continue
        rid = iv(room.Id)
        is_space = rid not in existing
        num = u"" if is_space else p_str(room, DB.BuiltInParameter.ROOM_NUMBER)
        name = u"" if is_space else p_str(room, DB.BuiltInParameter.ROOM_NAME)
        base = {"id": rid, "number": num, "name": name, "space": is_space}
        # skips keep key + args so a window can re-translate them (reason = text in `lang`)
        if room.Area <= 0 or room.Location is None:
            loc = room.Location
            if not is_space and loc is not None and in_crop(loc.Point.X, loc.Point.Y):
                skipped.append(dict(base, key="sk_unplaced", args=[], reason=T(lang, "sk_unplaced")))
            continue
        pt = room_point(room, in_crop, crop_box)
        if pt is None:            # not in this view (outside the crop)
            continue
        area = room.Area * SQFT_TO_M2
        if is_space and area < min_space_m2:
            spaces.append(None)   # counted only
            skipped.append(dict(base, key="sk_small", args=[round(area, 2), min_space_m2],
                                reason=T(lang, "sk_small", round(area, 2), min_space_m2)))
            continue
        kinds = []
        loops = room_loops(room, bopts, kinds, kcache)
        x, y = pt
        z = room.Location.Point.Z
        hit = _hit(doc, cands, mode, x, y, z)
        cover = None          # % of the room's sample points under the finish (None = room point covered)
        if hit is None:
            # room point in a gap (drain strip, split WC floor) or the finish lies outside the
            # crop: search the WHOLE room (detection must not depend on the crop), then put
            # the label anchor on that finish inside the crop when possible.
            samples = room_samples(room)
            near = _cands_near(cands, room)   # only finishes whose box overlaps the room (speed)
            counts = {}
            for (sx, sy) in samples:
                for c in near:
                    if _hit(doc, [c], mode, sx, sy, z) is not None:
                        k = iv(c["el"].Id)
                        counts[k] = counts.get(k, 0) + 1
            best, bn = None, 0
            for c in near:
                n = counts.get(iv(c["el"].Id), 0)
                if n > bn:
                    best, bn = c, n
            if best is not None and samples and float(bn) / len(samples) >= MIN_COVER:
                hit = best
                cover = int(round(100.0 * bn / len(samples)))
            if hit is not None:
                for (sx, sy) in samples:
                    if in_crop(sx, sy) and _hit(doc, [hit], mode, sx, sy, z) is not None:
                        x, y = sx, sy
                        break
        row = dict(base, area_m2=round(area, 2), x=x, y=y, z=z, loops=loops,
                   kinds=kinds if loops else [], band=False,
                   outline=_outline_xy(loops) if loops else [],
                   finish_id=None, finish_type=u"", keynote=u"", labelled=False, cover_pct=cover)
        if hit is None:
            row["status"] = "none"
        else:
            fid = cand_id(hit)
            row["finish_id"] = fid
            row["finish_link"] = _link_name(hit)
            row["finish_type"] = type_name(hit["type"])
            row["keynote"] = keynote_of(hit["type"])
            for (hx, hy) in labels.get(fid, []):
                if in_room(room, hx, hy):
                    row["labelled"] = True
                    break
            row["status"] = "labelled" if row["labelled"] else "finish"
        row["polys"] = _loops_xy(loops) if loops else []
        rows.append(row)
    return rows, skipped, labels, crop_box


def _loops_xy(loops):
    """Every loop as [(x, y)] (outer + holes), for point-in-room tests after a rollback."""
    out = []
    for lp in loops:
        pts = []
        for c in lp:
            q = list(c.Tessellate())
            for p in q[:-1]:
                pts.append((p.X, p.Y))
        if len(pts) >= 3:
            out.append(pts)
    return out


def _finish_scan(rows, skipped, labels, lang):
    """Shared end of scan(): 'only user of a labelled finish', space numbers, keys, order."""
    # a finish that serves only one room and has any label in the view counts as labelled there
    users = {}
    for r in rows:
        if r["finish_id"]:
            users[r["finish_id"]] = users.get(r["finish_id"], 0) + 1
    for r in rows:
        if r["status"] == "finish" and users.get(r["finish_id"]) == 1 and labels.get(r["finish_id"]):
            r["status"] = "labelled"
            r["labelled"] = True
    # spaces: S01, S02 ... top to bottom, left to right (stable for the same walls)
    sp = [r for r in rows if r["space"]]
    sp.sort(key=lambda r: (-round(r["y"], 1), round(r["x"], 1)))
    for i, r in enumerate(sp):
        r["number"] = u"S%02d" % (i + 1)
        r["name"] = T(lang, "space_name")
    for r in rows:
        r["key"] = r["number"] if r["space"] else str(r["id"])
    real = [r for r in rows if not r["space"]]
    real.sort(key=lambda r: (r["number"] or u"", r["name"] or u""))
    return real + sp, len(sp)


def _leaks(real_m2, temp_m2):
    return temp_m2 is not None and real_m2 > 0 and temp_m2 < real_m2 * LEAK_RATIO and \
        real_m2 - temp_m2 > LEAK_MIN_M2


def _merge(real_rows, real_skipped, temp_rows, temp_skipped, lang, notes, areas, t_areas, cut=None):
    """Real rooms keep their own outline from the model, except
      - a room that LEAKS (linked walls shrink it to < LEAK_RATIO of its area AND by more than
        LEAK_MIN_M2, e.g. P5 1645 'P. Ngủ' 229.94 -> 11.19 m² through the core), and
      - a room that is NOT ENCLOSED in the model (0 m²) but is with linked walls;
    those take the linked-wall outline. A space is kept only when its point is not inside a
    real room kept with its own outline (a living room cut by a linked wall stays one room)."""
    temp_by_id = dict((r["id"], r) for r in temp_rows if not r["space"])
    rows, own, used = [], [], set()
    for r in real_rows:
        t = temp_by_id.get(r["id"])
        if cut and r["id"] in cut and t is not None:     # cut by the user's split line
            rows.append(t)
            used.add(r["id"])
            continue
        if _leaks(r["area_m2"], t_areas.get(r["id"])):
            notes.append(T(lang, "leak", r["number"], r["name"], r["area_m2"], t_areas[r["id"]]))
            if t is not None:          # its true outline is in this view
                rows.append(t)
            used.add(r["id"])          # else: the room really lies outside the view -> left out
        else:
            rows.append(r)
            own.append(r)
            used.add(r["id"])
    skipped = []
    for s in real_skipped:
        if s.get("key") == "sk_unplaced" and s["id"] in temp_by_id:
            continue                   # handled below as "not enclosed"
        skipped.append(s)
    # rooms NOT enclosed in the model (0 m²) that are with linked walls (P5: the lift lobby,
    # a room named "1760 WC", 65.80 m²): use that outline
    for t in temp_rows:
        if t["space"] or t["id"] in used:
            continue
        if areas.get(t["id"], 0) <= 0:
            notes.append(T(lang, "unenclosed", t["number"], t["name"], t["area_m2"]))
            rows.append(t)
            used.add(t["id"])
    for t in temp_rows:
        if not t["space"]:
            continue      # real rooms were handled above (own outline, leaking or not enclosed)
        inside = False
        for r in own:
            if r.get("polys") and covers_loops(r["polys"], t["x"], t["y"]):
                inside = True
                break
        if not inside:
            rows.append(t)
    for s in temp_skipped:
        if s.get("key") == "sk_small":
            skipped.append(s)
    return rows, skipped


def row_label(r):
    if r.get("space"):
        return u"%s (%.2f m²)" % (r["number"], r["area_m2"])
    return u"%s %s" % (r["number"], r["name"])


def status_label(row, lang):
    return T(lang, {"labelled": "st_labelled", "finish": "st_finish", "none": "st_none"}[row["status"]])


# ===========================================================================
# 4b. Wall band (skirting / low paint strip): A = thin wall, C = dotted detail line
# ===========================================================================
def band_wall_types(doc):
    """Basic wall types, thinnest first (a band is a thin finish layer), AV_ first at equal width."""
    out = []
    for t in DB.FilteredElementCollector(doc).OfClass(DB.WallType):
        try:
            if t.Kind != DB.WallKind.Basic:
                continue
        except Exception:
            continue
        out.append(t)
    out.sort(key=lambda t: (int(round(t.Width * FT)), 0 if type_name(t).startswith(u"AV_") else 1,
                            type_name(t).lower()))
    return out


def wall_type_label(t):
    return u"%s   (%d mm)" % (type_name(t), int(round(t.Width * FT)))


def line_styles(doc):
    """[(name, GraphicsStyle)] of the line styles (subcategories of Lines), sorted by name."""
    out = []
    cat = doc.Settings.Categories.get_Item(DB.BuiltInCategory.OST_Lines)
    for sub in cat.SubCategories:
        try:
            gs = sub.GetGraphicsStyle(DB.GraphicsStyleType.Projection)
        except Exception:
            gs = None
        if gs is not None:
            out.append((sub.Name, gs))
    out.sort(key=lambda x: x[0].lower())
    return out


DOT_WORDS = (u"dot", u"chấm", u"cham")
DASH_WORDS = (u"dash", u"đứt", u"hidden")


def _dotty(name, words=DOT_WORDS + DASH_WORDS):
    n = nfc(name or u"").lower()
    for w in words:
        if w in n:
            return True
    return False


def default_line_style(names):
    """A dotted style: AV_ dotted, any dotted, AV_ dashed, any dashed, <Hidden>, else the first."""
    for words in (DOT_WORDS, DASH_WORDS):
        for av in (True, False):
            for n in names:
                if (not av or n.startswith(u"AV_")) and _dotty(n, words):
                    return n
    for n in names:
        if n == u"<Hidden>":
            return n
    return names[0] if names else u""


BAND_KINDS = (u"band", u"wallfin")    # skirting / low strip, full wall finish (v1.5); Comments mark kind


def existing_bands(doc, level, kind=u"band"):
    """Row keys that already have a band wall (or, kind 'wallfin', a wall finish) made by this
    tool on this level."""
    out = set()
    start = MARK + kind + u":"
    for w in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Walls) \
            .WhereElementIsNotElementType().WherePasses(DB.ElementLevelFilter(level.Id)):
        c = p_str(w, DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        if c.startswith(start):
            out.add(c[len(start):])
    return out


def _door_width(el):
    for src in (el, getattr(el, "Symbol", None)):
        if src is None:
            continue
        for bip in (DB.BuiltInParameter.DOOR_WIDTH, DB.BuiltInParameter.FAMILY_WIDTH_PARAM):
            p = src.get_Parameter(bip)
            if p is not None and p.HasValue and p.AsDouble() > 0:
                return p.AsDouble()
    return None


def door_list(doc, z, z_tol_mm=1500.0):
    """Doors of the host and of every loaded link near height z (feet, the room level):
    [{"pt": XYZ, "facing": XYZ or None, "corners": [(x, y)] of the box, "width": feet or None}]."""
    out = []

    def add(el, tr):
        loc = el.Location
        if not isinstance(loc, DB.LocationPoint):
            return
        p = loc.Point if tr is None else tr.OfPoint(loc.Point)
        if abs(p.Z - z) > z_tol_mm / FT:
            return
        try:
            f = el.FacingOrientation
            f = f if tr is None else tr.OfVector(f)
        except Exception:
            f = None
        corners = []
        bb = el.get_BoundingBox(None)
        if bb is not None:
            for a in (bb.Min.X, bb.Max.X):
                for b in (bb.Min.Y, bb.Max.Y):
                    q = DB.XYZ(a, b, bb.Min.Z)
                    if tr is not None:
                        q = tr.OfPoint(q)
                    corners.append((q.X, q.Y))
        out.append({"pt": p, "facing": f, "corners": corners, "width": _door_width(el)})

    for d in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Doors) \
            .WhereElementIsNotElementType():
        add(d, None)
    for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        ld = li.GetLinkDocument()
        if ld is None:
            continue
        tr = li.GetTotalTransform()
        for d in DB.FilteredElementCollector(ld).OfCategory(DB.BuiltInCategory.OST_Doors) \
                .WhereElementIsNotElementType():
            add(d, tr)
    return out


def _door_cuts(c, doors, tol):
    """[(from, to)] distances along curve c (feet) taken by doors in the wall next to it.
    Lines near the X / Y axes use the door's box along the wall (frame / architrave included);
    other lines and arcs use the door width centred on the door point (Cần xác nhận lại)."""
    L = c.Length
    if L <= 0:
        return []
    a = c.GetEndPoint(0)
    is_line = isinstance(c, DB.Line)
    if is_line:
        b = c.GetEndPoint(1)
        dx, dy = (b.X - a.X) / L, (b.Y - a.Y) / L
    cuts = []
    for d in doors:
        p = d["pt"]
        q = DB.XYZ(p.X, p.Y, a.Z)
        try:
            r = c.Project(q)
        except Exception:
            r = None
        if r is None or r.Distance > tol:
            continue
        w = d["width"]
        if is_line:
            f = d["facing"]
            if f is not None and abs(f.X * dx + f.Y * dy) > 0.3:
                continue                 # door in a wall at an angle to this one (corner)
            s = (q.X - a.X) * dx + (q.Y - a.Y) * dy
            lo = hi = None
            if (abs(dx) < 0.035 or abs(dy) < 0.035) and d["corners"]:
                ss = [(x - a.X) * dx + (y - a.Y) * dy for (x, y) in d["corners"]]
                lo, hi = min(ss), max(ss)
                if w and hi - lo > w * 1.6 + 400.0 / FT:   # box blown up by a swing: use the width
                    lo = hi = None
            if lo is None:
                if not w:
                    continue
                lo, hi = s - w / 2.0, s + w / 2.0
        else:
            if not w:
                continue
            p0, p1 = c.GetEndParameter(0), c.GetEndParameter(1)
            s = (r.Parameter - p0) / (p1 - p0) * L
            lo, hi = s - w / 2.0, s + w / 2.0
        if hi <= 0 or lo >= L:
            continue
        cuts.append((max(0.0, lo), min(L, hi)))
    return cuts


def _pieces(c, cuts, min_len):
    """Curve c minus the cut intervals; pieces shorter than min_len (feet) dropped."""
    L = c.Length
    cuts = sorted(cuts)
    free, cur = [], 0.0
    for lo, hi in cuts:
        if lo > cur:
            free.append((cur, lo))
        cur = max(cur, hi)
    if cur < L:
        free.append((cur, L))
    p0, p1 = c.GetEndParameter(0), c.GetEndParameter(1)
    out = []
    for a, b in free:
        if b - a < min_len:
            continue
        if a <= 1e-9 and b >= L - 1e-9:
            out.append(c)
            continue
        k = c.Clone()
        k.MakeBound(p0 + (p1 - p0) * a / L, p0 + (p1 - p0) * b / L)
        out.append(k)
    return out


def _mid_inside(curve, polys):
    m = curve.Evaluate(0.5, True)
    return covers_loops(polys, m.X, m.Y)


def _offset_curves(loop, d, polys):
    """The loop's curves moved d feet INTO the room (d < 0: into the wall), same count and
    order as the loop, corners trimmed; None when Revit can't offset it."""
    curves = list(loop)
    if abs(d) < 1e-6:
        return curves
    want_in = d > 0
    ref = 0
    for i in range(len(curves)):
        if curves[i].Length > curves[ref].Length:
            ref = i
    for sgn in (1.0, -1.0):
        try:
            oc = list(DB.CurveLoop.CreateViaOffset(loop, sgn * abs(d), DB.XYZ.BasisZ))
        except Exception:
            oc = None
        if oc and len(oc) == len(curves) and _mid_inside(oc[ref], polys) == want_in:
            m = curves[ref].Evaluate(0.5, True)
            r = oc[ref].Project(m)                      # same order as the loop?
            if r is not None and abs(r.Distance - abs(d)) < 0.01:
                return oc
    out = []                                            # fallback: curve by curve (corners not trimmed)
    for c in curves:
        got = None
        for sgn in (1.0, -1.0):
            try:
                o = c.CreateOffset(sgn * abs(d), DB.XYZ.BasisZ)
            except Exception:
                continue
            if _mid_inside(o, polys) == want_in:
                got = o
                break
        if got is None:
            return None
        out.append(got)
    return out


def _join_straight(items):
    """[(curve, kind)] -> consecutive straight pieces of the same kind in one line merged
    (a wall split at every T-junction becomes one band piece)."""
    out = []
    for c, k in items:
        if out and isinstance(c, DB.Line) and isinstance(out[-1][0], DB.Line) and out[-1][1] == k:
            p = out[-1][0]
            if p.GetEndPoint(1).DistanceTo(c.GetEndPoint(0)) < 0.003 and \
                    p.Direction.DotProduct(c.Direction) > 0.99999:
                out[-1] = (DB.Line.CreateBound(p.GetEndPoint(0), c.GetEndPoint(1)), k)
                continue
        out.append((c, k))
    return out


def band_paths(row, d, bcfg, doors, tol, lang):
    """Band path pieces at d feet into the room, along walls (and columns) only, doors left
    free. Returns (curves, n_door_cuts)."""
    keep = ("wall", "column") if bcfg.get("columns") else ("wall",)
    loops = row.get("loops") or []
    kinds = row.get("kinds") or []
    polys = row.get("polys") or []
    out, n_cut = [], 0
    for i, lp in enumerate(loops):
        k = kinds[i] if i < len(kinds) else []
        oc = _offset_curves(lp, d, polys)
        if oc is None:
            fail(T(lang, "band_offset", int(round(d * FT))))
        items = []
        for j in range(len(oc)):
            if j < len(k) and k[j] in keep:
                items.append((oc[j], k[j]))
        for c, kind in _join_straight(items):
            cuts = _door_cuts(c, doors, tol) if (bcfg.get("doors") and kind == "wall") else []
            n_cut += len(cuts)
            out.extend(_pieces(c, cuts, MIN_PIECE_MM / FT))
    return out, n_cut


def _overlaps_real_wall(doc, p, hw, own, kind=u"band"):
    """True when the band end p (half width hw, feet) lies inside or overlaps a wall that is not
    a band piece of this run (host model)."""
    r = hw + 2.0 / FT
    box = DB.Outline(DB.XYZ(p.X - r, p.Y - r, p.Z - 1.0), DB.XYZ(p.X + r, p.Y + r, p.Z + 10.0))
    start = MARK + kind + u":"
    for w in DB.FilteredElementCollector(doc).OfClass(DB.Wall) \
            .WherePasses(DB.BoundingBoxIntersectsFilter(box)):
        if iv(w.Id) in own:
            continue
        if p_str(w, DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).startswith(start):
            continue
        lc = w.Location
        if not isinstance(lc, DB.LocationCurve):
            continue
        cv = lc.Curve
        q = DB.XYZ(p.X, p.Y, cv.GetEndPoint(0).Z)
        try:
            rp = cv.Project(q)
        except Exception:
            rp = None
        if rp is not None and rp.Distance < w.Width / 2.0 + hw - 0.5 / FT:
            return True
    return False


def _flat(c, z):
    dz = z - c.GetEndPoint(0).Z
    if abs(dz) < 1e-9:
        return c
    return c.CreateTransformed(DB.Transform.CreateTranslation(DB.XYZ(0, 0, dz)))


def build_band(doc, view, row, level_id, bcfg, wtype, gstyle, doors, lang):
    """Inside the caller's transaction: band wall pieces (A) and / or dotted detail lines (C)
    for one room. Returns {"walls": n, "lines": n, "m": length, "m_line": length, "doors": n}."""
    off = float(bcfg.get("offset_mm") or 0.0) / FT
    hw = wtype.Width / 2.0 if wtype is not None else 0.0
    tol = (400.0 + abs(float(bcfg.get("offset_mm") or 0.0))) / FT + 2 * hw
    res = {"walls": 0, "lines": 0, "m": 0.0, "m_line": 0.0, "doors": 0}
    kind = bcfg.get("kind") or u"band"
    mark = u"%s%s:%s" % (MARK, kind, row["key"])
    if wtype is not None and bcfg.get("wall"):
        paths, nc = band_paths(row, off + hw, bcfg, doors, tol, lang)
        res["doors"] = nc
        h = float(bcfg.get("height_mm") or 0.0) / FT
        base = float(bcfg.get("base_mm") or 0.0) / FT
        made = []
        for c in paths:
            w = DB.Wall.Create(doc, c, wtype.Id, level_id, h, base, False, False)
            for end in (0, 1):
                try:
                    DB.WallUtils.DisallowWallJoinAtEnd(w, end)   # never merge with the real walls
                except Exception:
                    pass
            for bip, val in ((DB.BuiltInParameter.WALL_KEY_REF_PARAM, 0),          # wall centreline
                             (DB.BuiltInParameter.WALL_ATTR_ROOM_BOUNDING, 0)):   # rooms stay as they are
                p = w.get_Parameter(bip)
                if p is not None and not p.IsReadOnly:
                    p.Set(val)
            p = w.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
            if p is not None:
                p.Set(mark)
            made.append((w, c))
            res["m"] += c.Length * FT / 1000.0
        # corners: band pieces meeting end to end are joined to EACH OTHER (clean L / T corner);
        # free ends (doors, openings, separation lines) stay unjoined, so a band never joins the
        # real walls (user report 2026-10-28: corners overlapped, not joined)
        # Only where the corner does NOT overlap a real wall: there Revit would join the real wall
        # too and change it (P5 WCs: band 5 mm into the tile walls -> 87 existing elements
        # changed in a test). Those corners stay unjoined.
        res["joined"] = 0
        res["unjoined"] = 0
        own = set([iv(w.Id) for (w, c) in made])
        allowed = []
        for i in range(len(made)):
            w, c = made[i]
            for end in (0, 1):
                p = c.GetEndPoint(end)
                meets = False
                for j in range(len(made)):
                    if j == i:
                        continue
                    c2 = made[j][1]
                    if p.DistanceTo(c2.GetEndPoint(0)) < 0.004 or p.DistanceTo(c2.GetEndPoint(1)) < 0.004:
                        meets = True
                        break
                if not meets:
                    continue
                if _overlaps_real_wall(doc, p, hw, own, kind):
                    res["unjoined"] += 1
                    continue
                try:
                    DB.WallUtils.AllowWallJoinAtEnd(w, end)
                    allowed.append((w, end))
                except Exception:
                    pass
        doc.Regenerate()
        # safety: an end that still joined a wall that is not a band is unjoined again
        undo = False
        for (w, end) in allowed:
            bad = False
            try:
                for e in w.Location.get_ElementsAtJoin(end):
                    k = iv(e.Id)
                    if k != iv(w.Id) and k not in own:
                        bad = True
                        break
            except Exception:
                bad = False
            if bad:
                DB.WallUtils.DisallowWallJoinAtEnd(w, end)
                res["unjoined"] += 1
                undo = True
            else:
                res["joined"] += 1
        if undo:
            doc.Regenerate()
        if off >= 0:                    # finish side (exterior face) towards the room
            polys = row.get("polys") or []
            for w, c in made:
                m = c.Evaluate(0.5, True)
                o = w.Orientation
                t = hw + 30.0 / FT
                if not covers_loops(polys, m.X + o.X * t, m.Y + o.Y * t) and \
                        covers_loops(polys, m.X - o.X * t, m.Y - o.Y * t):
                    w.Flip()
        res["walls"] = len(made)
        res["pieces"] = made              # (wall, curve): the caller may label the longest one
    if gstyle is not None and bcfg.get("line"):
        paths, nc = band_paths(row, off, bcfg, doors, tol, lang)
        res["doors"] = max(res["doors"], nc)
        z = view.GenLevel.ProjectElevation if view.GenLevel is not None else 0.0
        for c in paths:
            dc = doc.Create.NewDetailCurve(view, _flat(c, z))
            dc.LineStyle = gstyle
            res["lines"] += 1
            res["m_line"] += c.Length * FT / 1000.0
    return res


# ===========================================================================
# 4c. Stairs cut out of new finish floors
# ===========================================================================
def stair_footprints(doc, z, tol_mm=600.0):
    """[(CurveLoop, (x0, y0, x1, y1))] in host coordinates: footprints of the runs and landings
    of every stair (host + links) reaching level height z (feet): starting there, or arriving
    from the level below."""
    out = []
    tol = tol_mm / FT
    for d, tr in _sources(doc):
        for st in DB.FilteredElementCollector(d).OfCategory(DB.BuiltInCategory.OST_Stairs) \
                .WhereElementIsNotElementType():
            bb = st.get_BoundingBox(None)
            if bb is None or not hasattr(st, "GetStairsRuns"):
                continue
            a, b = bb.Min, bb.Max
            if tr is not None:
                a, b = tr.OfPoint(a), tr.OfPoint(b)
            if min(a.Z, b.Z) > z + tol or max(a.Z, b.Z) < z - tol:
                continue
            ids = []
            try:
                for i in st.GetStairsRuns():
                    ids.append(i)
                for i in st.GetStairsLandings():
                    ids.append(i)
            except Exception:
                continue
            # the stair is cut out as ONE outline: the convex hull of its runs and landings, so the
            # well between the flights (open to the level below) goes too (user report 2026-10-28:
            # a strip of floor was built in the stairwell between the two flights of S08)
            pts, z0 = [], None
            for i in ids:
                try:
                    lp = d.GetElement(i).GetFootprintBoundary()
                except Exception:
                    lp = None
                if lp is None:
                    continue
                if tr is not None:
                    lp = DB.CurveLoop.CreateViaTransform(lp, tr)
                for c in lp:
                    for q in c.Tessellate():
                        pts.append((q.X, q.Y))
                        z0 = q.Z
            loop = _hull_loop(pts, z0)
            if loop is None:
                continue
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            out.append((loop, (min(xs), min(ys), max(xs), max(ys))))
    return out


def _hull_loop(pts, z):
    """CurveLoop (counter-clockwise lines at height z) of the convex hull of 2D points, or None."""
    pts = sorted(set([(round(x, 6), round(y, 6)) for (x, y) in pts]))
    if len(pts) < 3 or z is None:
        return None

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 1e-9:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 1e-9:
            upper.pop()
        upper.append(p)
    hull = []
    for p in lower[:-1] + upper[:-1]:      # drop corners closer than 1 mm to the previous one
        if not hull or ((p[0] - hull[-1][0]) ** 2 + (p[1] - hull[-1][1]) ** 2) ** 0.5 >= 0.003:
            hull.append(p)
    if len(hull) > 3 and ((hull[0][0] - hull[-1][0]) ** 2 + (hull[0][1] - hull[-1][1]) ** 2) ** 0.5 < 0.003:
        hull.pop()
    if len(hull) < 3:
        return None
    loop = DB.CurveLoop()
    try:
        for i in range(len(hull)):
            a, b = hull[i], hull[(i + 1) % len(hull)]
            loop.Append(DB.Line.CreateBound(DB.XYZ(a[0], a[1], z), DB.XYZ(b[0], b[1], z)))
    except Exception:
        return None
    return loop if not loop.IsOpen() else None


def _at_z(loop, z):
    """Copy of a CurveLoop moved to height z (footprints are flat)."""
    c0 = None
    for c in loop:
        c0 = c
        break
    if c0 is None:
        return None
    dz = z - c0.GetEndPoint(0).Z
    return DB.CurveLoop.CreateViaTransform(loop, DB.Transform.CreateTranslation(DB.XYZ(0, 0, dz)))


def _point_on(loops, n=9):
    """A point inside the loops (outer minus holes), nearest the middle of their box, or None."""
    xs, ys = [], []
    for poly in loops:
        for (x, y) in poly:
            xs.append(x)
            ys.append(y)
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    best, bd = None, None
    for i in range(n):
        for j in range(n):
            x = x0 + (x1 - x0) * (i + 0.5) / n
            y = y0 + (y1 - y0) * (j + 0.5) / n
            if covers_loops(loops, x, y):
                d = (x - cx) ** 2 + (y - cy) ** 2
                if bd is None or d < bd:
                    best, bd = (x, y), d
    return best


def _up(face):
    try:
        bb = face.GetBoundingBox()
        n = face.ComputeNormal(DB.UV((bb.Min.U + bb.Max.U) / 2.0, (bb.Min.V + bb.Max.V) / 2.0))
        return n.Z > 0.99
    except Exception:
        return False


def cut_stairs(room_loops, row_polys, stairs):
    """Room outline minus the stair footprints. Returns (regions, removed m²): regions =
    [[CurveLoop, ...], ...], one per separate floor piece (outer + holes) at the room's height;
    (None, 0) when no stair overlaps the room or the cut fails (the full outline is then used)."""
    from System.Collections.Generic import List
    if not room_loops or not stairs:
        return None, 0.0
    xs, ys = [], []
    for poly in row_polys or []:
        for (x, y) in poly:
            xs.append(x)
            ys.append(y)
    if not xs:
        return None, 0.0
    rx0, ry0, rx1, ry1 = min(xs), min(ys), max(xs), max(ys)
    near = []
    for lp, b in stairs:
        if not (b[2] < rx0 or b[0] > rx1 or b[3] < ry0 or b[1] > ry1):
            near.append(lp)
    if not near:
        return None, 0.0
    z = None
    for c in room_loops[0]:
        z = c.GetEndPoint(0).Z
        break
    try:
        base = List[DB.CurveLoop]()
        for lp in room_loops:
            base.Add(lp)
        solid = DB.GeometryCreationUtilities.CreateExtrusionGeometry(base, DB.XYZ.BasisZ, 1.0)
    except Exception:
        return None, 0.0
    v0 = solid.Volume
    for lp in near:
        try:
            l = List[DB.CurveLoop]()
            l.Add(_at_z(lp, z - 0.5))
            cutter = DB.GeometryCreationUtilities.CreateExtrusionGeometry(l, DB.XYZ.BasisZ, 2.0)
            res = DB.BooleanOperationsUtils.ExecuteBooleanOperation(
                solid, cutter, DB.BooleanOperationsType.Difference)
        except Exception:
            continue
        if res is not None and res.Volume > 1e-6:
            solid = res
    removed = v0 - solid.Volume              # 1 ft high: volume = plan area in ft²
    if removed < 0.01 / SQFT_TO_M2:          # less than 0.01 m² cut: the stair is not in the room
        return None, 0.0
    down = DB.Transform.CreateTranslation(DB.XYZ(0, 0, -1.0))
    regions = []
    for f in solid.Faces:
        if not _up(f):
            continue
        loops = []
        for lp in f.GetEdgesAsCurveLoops():
            loops.append(DB.CurveLoop.CreateViaTransform(lp, down))
        if loops:
            regions.append(loops)
    if not regions:
        return None, 0.0
    return regions, removed * SQFT_TO_M2


# ===========================================================================
# 5. Run (modifies the model)
# ===========================================================================
def _num(v):
    if v is None or v == u"" or v == "":
        return None
    try:
        return float(str(v).replace(u",", u"."))
    except Exception:
        return None


def is_keynote_type(t):
    return t is not None and t.Category is not None and \
        iv(t.Category.Id) == int(DB.BuiltInCategory.OST_KeynoteTags)


def _key_source(tag):
    p = tag.get_Parameter(DB.BuiltInParameter.KEY_SOURCE_PARAM)
    return (p.AsValueString() or u"") if p is not None else u""


def find_keynote_seed(doc, view):
    """A placed ELEMENT keynote tag that can be copied into this view: one in the view itself,
    else one in another view whose tagged element is visible here. The API cannot set a
    keynote tag's Key Source (read-only; IndependentTag.Create leaves it 'None' = blank
    label), so labels are made by copying such a tag and pointing it at the finish
    (tested on P5 2026-10-26). Returns the tag or None."""
    others = []
    for t in DB.FilteredElementCollector(doc).OfClass(DB.IndependentTag):
        try:
            if _key_source(t) != u"Element" or not t.TagText:
                continue
        except Exception:
            continue
        if t.OwnerViewId == view.Id:
            return t
        others.append(t)
    if not others:
        return None
    snap = None
    try:
        import av_autodim as _AD
        snap = _AD._snap(doc, view)                          # the run's snapshot (speed 2026-11-07)
    except Exception:
        snap = None
    if snap is not None:
        visible = snap[1]
    else:
        visible = set(iv(i) for i in DB.FilteredElementCollector(doc, view.Id)
                      .WhereElementIsNotElementType().ToElementIds())
    for t in others:
        try:
            ids = list(t.GetTaggedLocalElementIds())
        except Exception:
            continue
        if ids and iv(ids[0]) in visible:
            return t
    return None


def _linked_id(ref):
    """Id (int) of the linked element a link reference points at; -1 for the open model."""
    try:
        v = ref.LinkedElementId
        return iv(v) if v is not None else -1
    except Exception:
        return -1


def _new_keynote(doc, view, seed, ref):
    """Copy the seed into the view and point it at ref (keeps Key Source = Element)."""
    from System.Collections.Generic import List
    ids = List[DB.ElementId]()
    ids.Add(seed.Id)
    src = doc.GetElement(seed.OwnerViewId)
    new = list(DB.ElementTransformUtils.CopyElements(src, ids, view, DB.Transform.Identity, DB.CopyPasteOptions()))
    if not new:
        raise Exception("keynote copy failed")
    tag = doc.GetElement(new[0])
    target = ref.ElementId
    old = List[DB.Reference]()
    same = False
    tlink = _linked_id(ref)
    for r in tag.GetTaggedReferences():
        if r.ElementId == target and _linked_id(r) == tlink:
            same = True            # the seed already tags this element: keep that reference
        else:
            old.Add(r)
    if not same:
        add = List[DB.Reference]()
        add.Add(ref)
        tag.AddReferences(add)
    if old.Count:
        tag.RemoveReferences(old)
    return tag


def _place_label(doc, view, el, tag_type, x, y, z, cfg, seed=None, ref=None):
    """Tag the finish at the room point (paper offsets times the view scale). ref: the
    Reference to tag (a link reference for a finish in a link); None = the element itself."""
    s = float(view.Scale or 100) / FT
    end = DB.XYZ(x, y - float(cfg["tag_offset_mm"]) * s, z)
    if ref is None:
        ref = DB.Reference(el)
    leader = leader_mode(cfg.get("leader")) == "always"
    if leader:
        head =DB.XYZ(end.X + float(cfg["leader_dx_mm"]) * s, end.Y - float(cfg["leader_dy_mm"]) * s, z)
    else:
        head = end
    if seed is not None:
        tag = _new_keynote(doc, view, seed, ref)
        if tag.GetTypeId() != tag_type.Id:
            tag.ChangeTypeId(tag_type.Id)
        tag.TagOrientation = DB.TagOrientation.Horizontal
        tag.HasLeader = leader
    else:
        tag = DB.IndependentTag.Create(doc, tag_type.Id, view.Id, ref, leader,
                                       DB.TagOrientation.Horizontal, head)
    if leader:
        try:
            tag.LeaderEndCondition = DB.LeaderEndCondition.Free
        except Exception:
            pass
    tag.TagHeadPosition = head
    if leader:
        try:
            tag.SetLeaderEnd(ref, end)
        except Exception:
            pass
    return tag


# ===========================================================================
# 4b. Label placement (v1.7): find a free spot for each label
# ===========================================================================
# Everything below works in PAPER mm on the view plane (u = view right, v = view up), so the
# limits read the same at 1:25 and 1:100.
LABEL_GAP_MM = 1.0       # clear space kept around a label (paper mm)
TIGHT_MM = 1.0           # narrow rooms, 2nd try: no clear space, label box may reach this far over the room line
LEADER_REACH_MM = 25.0   # a label with a leader may sit up to this far outside its room (paper mm)
SOFT_WEIGHT = 20.0      # cost of covering a door / furniture / fixture fully (paper mm of distance)
EDGE_WEIGHT = 6.0        # cost per wall line a label with a leader crosses (paper mm of distance)
UP_WEIGHT = 0.3          # a little extra cost for going ABOVE the target: labels sit under the room name
MIN_VISIBLE = 0.95       # only rooms (almost) fully inside the view get a label: a room cut by the crop
                         # belongs to the next apartment / area (user, 2026-11-03: "no" labels for the next
                         # apartment). G19: own rooms 100 % in view, neighbours 8-75 %. Corridors, lobbies
                         # and common areas are the exception (is_common, MIN_VISIBLE_COMMON).
CROP_MARGIN_MM = 2.0     # labels stay this far inside the view crop
LOCAL_REACH_MM = 20.0    # fine search round the target first: this far (paper mm) ...
LOCAL_STEP_MM = 1.5      # ... in steps of this (P5 ACD.04.11), `Cần xác nhận lại`
WALL_LABEL_INTO_MM = 9.0 # wall label (skirting / wall finish): about this far into the room from the
                         # wall, leader to the wall face (CT5 sheets: WF-01 boxes with leaders). Cần xác nhận lại
LEADER_MODES = ("auto", "always", "never")


def leader_mode(v):
    """cfg 'leader': 'auto' (only when the label does not fit inside its room), 'always', 'never';
    True / False from older settings and agent inputs = 'always' / 'never'."""
    if v is True:
        return "always"
    if v is False or v is None:
        return "never"
    v = u"%s" % v
    return v if v in LEADER_MODES else "auto"


def _overlap(a, b):
    """Overlap area of two boxes (x0, y0, x1, y1)."""
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0.0


def _seg_hits_box(p, q, b):
    """True when the segment p-q passes through the inside of box b (Liang-Barsky)."""
    x0, y0 = p
    dx, dy = q[0] - x0, q[1] - y0
    t0, t1 = 0.0, 1.0
    for pp, qq in ((-dx, x0 - b[0]), (dx, b[2] - x0), (-dy, y0 - b[1]), (dy, b[3] - y0)):
        if abs(pp) < 1e-12:
            if qq <= 0:
                return False
            continue
        r = qq / pp
        if pp < 0:
            if r > t1:
                return False
            if r > t0:
                t0 = r
        else:
            if r < t0:
                return False
            if r < t1:
                t1 = r
    return t1 - t0 > 1e-9


def _edges(polys):
    out = []
    for poly in polys:
        n = len(poly)
        for i in range(n):
            out.append((poly[i], poly[(i + 1) % n]))
    return out


def _box_inside(b, polys, edges):
    """Box fully inside the room: its corners are in (holes counted) and no boundary line or
    corner of the room (column, hole) lies inside it."""
    for (x, y) in ((b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3]), ((b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0)):
        if not covers_loops(polys, x, y):
            return False
    for p, q in edges:
        if _seg_hits_box(p, q, b):
            return False
    return True


def best_spot(w, h, polys, target, hard, soft, walls, in_crop, mode="auto", leader_end=None,
              gap=LABEL_GAP_MM, reach=LEADER_REACH_MM):
    """Where to put a label of w x h (paper mm, all coordinates paper mm on the view plane).
    polys: the room loops; target: where the label's centre would ideally be; hard: boxes it must
    not touch (other labels, text, room tags, dimension text); soft: boxes it should avoid (doors,
    furniture, fixtures); walls: boundary lines of ALL rooms (crossed by a label outside its room);
    in_crop(x, y): inside the view. mode: 'auto' | 'always' | 'never' (leader).
    Returns {"c": (x, y) centre, "inside": bool, "leader": bool} or None (nowhere free)."""
    own = _edges(polys)
    xs = [p[0] for poly in polys for p in poly]
    ys = [p[1] for poly in polys for p in poly]
    if not xs:
        return None
    rx0, ry0, rx1, ry1 = min(xs), min(ys), max(xs), max(ys)
    hw, hh = w / 2.0 + gap, h / 2.0 + gap
    end = leader_end or target
    # only what lies near this room is checked (IronPython: 110 boxes x 900 spots took ~1 s a room)
    m = reach + max(w, h) + gap
    near = (rx0 - m, ry0 - m, rx1 + m, ry1 + m)
    hard = [o for o in hard if _overlap(o, near)]
    soft = [o for o in soft if _overlap(o, near)]
    walls = [(p, q) for (p, q) in walls
             if not (max(p[0], q[0]) < near[0] or min(p[0], q[0]) > near[2] or
                     max(p[1], q[1]) < near[1] or min(p[1], q[1]) > near[3])]
    crop_memo = {}

    def crop_ok(x, y):
        k = (round(x, 2), round(y, 2))
        v = crop_memo.get(k)
        if v is None:
            v = crop_memo[k] = bool(in_crop(x, y))
        return v

    def grid(x0, y0, x1, y1, n_max):
        if x1 < x0 or y1 < y0:
            return []
        step = max(1.0, max(x1 - x0, y1 - y0) / float(n_max))
        tx, ty = target
        pts = []
        y = y0
        while y <= y1 + 1e-9:
            x = x0
            while x <= x1 + 1e-9:
                pts.append((((x - tx) ** 2 + (y - ty) ** 2) ** 0.5, x, y))
                x += step
            y += step
        pts.sort()
        return pts

    def cost(c, b, outside):
        d = ((c[0] - target[0]) ** 2 + (c[1] - target[1]) ** 2) ** 0.5
        d += UP_WEIGHT * max(0.0, c[1] - target[1])
        area = (b[2] - b[0]) * (b[3] - b[1])
        for s in soft:
            o = _overlap(b, s)
            if o:
                d += SOFT_WEIGHT * o / area
        if outside:
            for p, q in walls:
                if _seg_hits_box(p, q, b):
                    d += EDGE_WEIGHT
        return d

    def free(b):
        for o in hard:
            if b[0] < o[2] and o[0] < b[2] and b[1] < o[3] and o[1] < b[3]:
                return False
        e = CROP_MARGIN_MM
        for (x, y) in ((b[0] - e, b[1] - e), (b[2] + e, b[1] - e), (b[2] + e, b[3] + e), (b[0] - e, b[3] + e)):
            if not crop_ok(x, y):
                return False
        return True

    def search(pts, inside_only, keep_end_clear, outside, tight=False):
        """tight: no clear space, and the label box may reach TIGHT_MM over the room line (a tag
        box has an empty margin round its text; G19 narrow WC ceiling tags sit like that)."""
        best, bc = None, None
        bw, bh = (w / 2.0, h / 2.0) if tight else (hw, hh)
        iw, ih = (w / 2.0 - TIGHT_MM, h / 2.0 - TIGHT_MM) if tight else (hw, hh)
        for d, cx, cy in pts:
            if bc is not None and d >= bc:
                break                         # sorted by distance: nothing further can be cheaper
            c = (cx, cy)
            b = (cx - bw, cy - bh, cx + bw, cy + bh)
            if not free(b):
                continue
            if keep_end_clear and b[0] <= end[0] <= b[2] and b[1] <= end[1] <= b[3]:
                continue
            if inside_only and not _box_inside((cx - iw, cy - ih, cx + iw, cy + ih), polys, own):
                continue
            k = cost(c, b, outside)
            if bc is None or k < bc:
                best, bc = c, k
        return best

    lead = mode == "always"
    # a fine grid round the target first: on a big room / ceiling the 24-step grid below is ~20 mm
    # coarse and jumps over the small free pockets between lights (P5 ACD.04.11: the corridor ceiling,
    # 174 x 482 paper mm; the user put the tag between four downlights, 4 mm from the target)
    tx, ty = target
    R = LOCAL_REACH_MM
    c = None
    if max(rx1 - rx0, ry1 - ry0) > 2.0 * R:
        c = search(grid(max(rx0 + hw, tx - R), max(ry0 + hh, ty - R), min(rx1 - hw, tx + R),
                        min(ry1 - hh, ty + R), int(2.0 * R / LOCAL_STEP_MM)), True, lead, False)
    if c is not None:
        return {"c": c, "inside": True, "leader": lead}
    inside_pts = grid(rx0 + hw, ry0 + hh, rx1 - hw, ry1 - hh, 24)
    c = search(inside_pts, True, lead, False)
    if c is None:                             # narrow room: try again tight
        tw, th = w / 2.0 - TIGHT_MM, h / 2.0 - TIGHT_MM
        c = search(grid(rx0 + tw, ry0 + th, rx1 - tw, ry1 - th, 24), True, lead, False, True)
    if c is not None:
        return {"c": c, "inside": True, "leader": lead}
    # does not fit in the room: look around it (with a leader unless 'never')
    out_pts = grid(rx0 - reach, ry0 - reach, rx1 + reach, ry1 + reach, 30)
    c = search(out_pts, False, mode != "never", True)
    if c is not None:
        return {"c": c, "inside": False, "leader": mode != "never"}
    return None


class LabelPlacer(object):
    """Collects what is already drawn in a view once, then places each new label on a free spot
    of its room (or just outside it with a leader). Placed labels become obstacles for the next."""

    SOFT_CATS = ("OST_Doors", "OST_Windows", "OST_Furniture", "OST_FurnitureSystems", "OST_Casework",
                 "OST_PlumbingFixtures", "OST_SpecialityEquipment", "OST_MechanicalEquipment",
                 "OST_Columns", "OST_StructuralColumns", "OST_Stairs", "OST_GenericModel",
                 "OST_ElectricalEquipment")

    def __init__(self, doc, view, rows, cfg):
        self.doc, self.view = doc, view
        self.s = float(view.Scale or 100) / FT          # feet per paper mm
        r, u = view.RightDirection, view.UpDirection
        self.r, self.u = (r.X, r.Y), (u.X, u.Y)
        self.mode = leader_mode(cfg.get("leader"))
        self.offset = float(cfg.get("tag_offset_mm") or 0.0)
        self.sizes = {}
        test, _box = crop_test(view)
        self.crop_xy = test                              # model feet
        self.in_crop = lambda x, y: test(*self.xy(x, y))  # paper mm
        self.hard, self.soft = [], []
        self._annotations()
        self._model()
        self.walls = []
        for row in rows:
            self.walls.extend(_edges(self.polys(row)))

    # ---- coordinates -------------------------------------------------------------
    def uv(self, x, y):
        return ((x * self.r[0] + y * self.r[1]) / self.s, (x * self.u[0] + y * self.u[1]) / self.s)

    def xy(self, a, b):
        a, b = a * self.s, b * self.s
        return (a * self.r[0] + b * self.u[0], a * self.r[1] + b * self.u[1])

    def box(self, bb):
        pts = [self.uv(x, y) for x in (bb.Min.X, bb.Max.X) for y in (bb.Min.Y, bb.Max.Y)]
        return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))

    def polys(self, row):
        return [[self.uv(x, y) for (x, y) in poly] for poly in (row.get("polys") or [])]

    # ---- what is already in the view -----------------------------------------------
    def _annotations(self):
        doc, view = self.doc, self.view
        vid = iv(view.Id)
        # inside an Auto annotate run the view's own elements come without Revit's visibility pass
        # (2.8 s on a view never drawn yet, speed 2026-11-06); elsewhere it is the view collector
        try:
            import av_autodim as _AD
            els = _AD.owned_by_view(doc, view)
        except Exception:
            els = DB.FilteredElementCollector(doc, view.Id).WhereElementIsNotElementType()
        for e in els:
            try:
                if e.Category is None or iv(e.OwnerViewId) != vid:
                    continue
                if isinstance(e, DB.SpotDimension) or isinstance(e, DB.IndependentTag) or \
                        isinstance(e, DB.SpatialElementTag) or isinstance(e, DB.TextNote) or \
                        isinstance(e, DB.AnnotationSymbol):
                    bb = e.get_BoundingBox(view)
                    if bb is not None:
                        self.hard.append(self.box(bb))
                elif isinstance(e, DB.Dimension):
                    self._dim(e)
            except Exception:
                continue

    def _dim(self, d):
        """A dimension blocks its text and its line, not the whole box of its witness lines."""
        th = 3.0                              # paper mm: dimension text height + a little
        segs = list(d.Segments) if d.NumberOfSegments else [d]
        try:
            dr = d.Curve.Direction
            dd = self.uv(dr.X, dr.Y)
            n = (dd[0] ** 2 + dd[1] ** 2) ** 0.5 or 1.0
            dd = (dd[0] / n, dd[1] / n)
        except Exception:
            dd = None
        for sg in segs:
            try:
                txt = sg.ValueString or u""
                tp = sg.TextPosition
                o = sg.Origin
                val = sg.Value or 0.0
            except Exception:
                continue
            if tp is not None:
                c = self.uv(tp.X, tp.Y)
                half = max(2.0, 1.0 * len(txt))   # ~2 paper mm per character
                if dd is not None and abs(dd[1]) > abs(dd[0]):     # vertical dimension: text turned
                    self.hard.append((c[0] - th / 2.0, c[1] - half, c[0] + th / 2.0, c[1] + half))
                else:
                    self.hard.append((c[0] - half, c[1] - th / 2.0, c[0] + half, c[1] + th / 2.0))
            if o is not None and dd is not None and val:
                c = self.uv(o.X, o.Y)
                L = val / self.s / 2.0
                p, q = (c[0] - dd[0] * L, c[1] - dd[1] * L), (c[0] + dd[0] * L, c[1] + dd[1] * L)
                self.hard.append((min(p[0], q[0]) - 0.5, min(p[1], q[1]) - 0.5,
                                  max(p[0], q[0]) + 0.5, max(p[1], q[1]) + 0.5))

    def _model(self):
        from System.Collections.Generic import List
        cats = List[DB.BuiltInCategory]()
        for n in self.SOFT_CATS:
            try:
                cats.Add(getattr(DB.BuiltInCategory, n))
            except Exception:
                pass
        try:
            # inside an Auto annotate run: the run's visible-element snapshot, no new visibility
            # pass on a view just changed by the dimensions (speed 2026-11-07)
            try:
                import av_autodim as _AD
                col = _AD.host_in_view(self.doc, self.view)
            except Exception:
                col = DB.FilteredElementCollector(self.doc, self.view.Id)
            els = col.WherePasses(DB.ElementMulticategoryFilter(cats)).WhereElementIsNotElementType()
        except Exception:
            return
        for e in els:
            try:
                bb = e.get_BoundingBox(self.view)
                if bb is not None:
                    self.soft.append(self.box(bb))
            except Exception:
                continue

    # ---- one label -------------------------------------------------------------------
    def place_on_wall(self, tag, row, wall, curve, key, into_mm=None):
        """A wall label (skirting / wall finish): leader end at the middle of the band piece, label
        about `into_mm` (paper) into the room from there, on a free spot."""
        if into_mm is None:
            into_mm = WALL_LABEL_INTO_MM
        m = curve.Evaluate(0.5, True)
        try:
            d = curve.ComputeDerivatives(0.5, True).BasisX.Normalize()
        except Exception:
            a, b = curve.GetEndPoint(0), curve.GetEndPoint(1)
            d = (b - a).Normalize()
        polys = row.get("polys") or []
        step = 300.0 / FT
        nx, ny = -d.Y, d.X
        if not covers_loops(polys, m.X + nx * step, m.Y + ny * step):
            nx, ny = -nx, -ny
        end = self.uv(m.X, m.Y)
        n = self.uv(m.X + nx, m.Y + ny)
        L = ((n[0] - end[0]) ** 2 + (n[1] - end[1]) ** 2) ** 0.5 or 1.0
        target = (end[0] + (n[0] - end[0]) / L * into_mm, end[1] + (n[1] - end[1]) / L * into_mm)
        return self.place(tag, row, DB.Reference(wall), key, target, end, "always")

    def visible(self, row, n=8):
        """Share of the room (grid samples) that lies inside the view crop."""
        polys = row.get("polys") or []
        xs = [p[0] for poly in polys for p in poly]
        ys = [p[1] for poly in polys for p in poly]
        if not xs:
            return 1.0
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        inside = seen = 0
        for i in range(n):
            for j in range(n):
                x = x0 + (x1 - x0) * (i + 0.5) / n
                y = y0 + (y1 - y0) * (j + 0.5) / n
                if covers_loops(polys, x, y):
                    inside += 1
                    if self.crop_xy(x, y):
                        seen += 1
        return float(seen) / inside if inside else 1.0

    def size(self, tag, key):
        """(w, h, dx, dy): the label's box in paper mm and its centre relative to the head."""
        if key in self.sizes:
            return self.sizes[key]
        bb = tag.get_BoundingBox(self.view)
        if bb is None:
            self.doc.Regenerate()
            bb = tag.get_BoundingBox(self.view)
        h = tag.TagHeadPosition
        b = self.box(bb)
        c = self.uv(h.X, h.Y)
        out = (b[2] - b[0], b[3] - b[1], (b[0] + b[2]) / 2.0 - c[0], (b[1] + b[3]) / 2.0 - c[1])
        self.sizes[key] = out
        return out

    def place(self, tag, row, ref, key, target=None, end=None, mode=None):
        """Move the (leader-less) tag to the best free spot. Returns 'inside' | 'outside' |
        'crowded' (nowhere free: left at the room point). target / end (paper mm, view plane) and
        mode: given by wall labels (leader to the wall face); default = the room point."""
        w, h, dx, dy = self.size(tag, key)
        polys = self.polys(row)
        pt = self.uv(row["x"], row["y"])
        mode = mode or self.mode
        if target is None:
            target = (pt[0], pt[1] - self.offset)
            end = pt
            if mode == "always":
                target = (pt[0] + float(DEFAULTS["leader_dx_mm"]), pt[1] - self.offset - float(DEFAULTS["leader_dy_mm"]))
                end = (pt[0], pt[1] - self.offset)
        elif end is None:
            end = target
        spot = best_spot(w, h, polys, target, self.hard, self.soft, self.walls, self.in_crop,
                         mode, end)
        z = tag.TagHeadPosition.Z
        if spot is None:
            c = (pt[0] + dx, pt[1] + dy)
            leader, how = False, "crowded"
        else:
            c = spot["c"]
            leader, how = spot["leader"], ("inside" if spot["inside"] else "outside")
        hx, hy = self.xy(c[0] - dx, c[1] - dy)
        tag.TagHeadPosition = DB.XYZ(hx, hy, z)
        if leader:
            ex, ey = self.xy(end[0], end[1])
            tag.HasLeader = True
            try:
                tag.LeaderEndCondition = DB.LeaderEndCondition.Free
            except Exception:
                pass
            try:
                tag.SetLeaderEnd(ref, DB.XYZ(ex, ey, z))
            except Exception:
                pass
        self.hard.append((c[0] - w / 2.0, c[1] - h / 2.0, c[0] + w / 2.0, c[1] + h / 2.0))
        return how


def _new_label(doc, view, el, tag_type, x, y, z, seed=None, ref=None):
    """A label without leader at the room point (moved by LabelPlacer afterwards)."""
    if ref is None:
        ref = DB.Reference(el)
    p = DB.XYZ(x, y, z)
    if seed is not None:
        tag = _new_keynote(doc, view, seed, ref)
        if tag.GetTypeId() != tag_type.Id:
            tag.ChangeTypeId(tag_type.Id)
        tag.TagOrientation = DB.TagOrientation.Horizontal
        tag.HasLeader = False
    else:
        tag = DB.IndependentTag.Create(doc, tag_type.Id, view.Id, ref, False,
                                       DB.TagOrientation.Horizontal, p)
    tag.TagHeadPosition = p
    return tag


def run(doc, uidoc, inputs=None, scan_result=None):
    """Label / build the room finishes. inputs: see DEFAULTS. scan_result: the scan the
    window was built from (saves a second space search); None = scan now. Returns a report dict:
    {"view", "mode", "made": [...], "labelled": n, "built": n, "skipped": [...],
     "failed": [...], "notes": [...], "count"}."""
    cfg = dict(DEFAULTS)
    cfg.update(inputs or {})
    lang = cfg.get("lang") or "en"
    view = doc.GetElement(eid(cfg["view_id"])) if cfg.get("view_id") else doc.ActiveView
    sc = scan_result or scan(doc, view, lang, cfg.get("type_prefix") or u"",
                             bool(cfg.get("detect_spaces")), float(cfg.get("min_space_m2") or 0),
                             [tuple(l) for l in (cfg.get("split_lines") or [])],
                             bool(cfg.get("skip_shafts", True)))
    mode = sc["mode"]
    notes = list(sc.get("warn") or []) + list(sc.get("notes") or [])
    n_small = len([s for s in sc["skipped"] if s.get("key") == "sk_small"])
    if n_small:
        notes.append(T(lang, "n_small", n_small, float(cfg.get("min_space_m2") or 0)))
    tag_type = resolve_tag_type(doc, mode, cfg.get("tag_type"), lang, notes) if cfg.get("label") else None
    who = owned_by_other(doc, view.Id)
    if who:
        fail(T(lang, "owned", view.Name, who))
    seed = None
    if is_keynote_type(tag_type):
        seed = find_keynote_seed(doc, view)
        if seed is None and cfg.get("seed_id"):
            # many views: a keynote placed earlier in the same batch (another view) is copied
            try:
                seed = doc.GetElement(eid(cfg["seed_id"]))
            except Exception:
                seed = None
        if seed is None:
            # v1.7: no hand-placed keynote to copy -> use the floor / ceiling tag the model uses
            # most instead of making no label at all (G19 user run 2026-11-03: the remembered
            # keynote type gave 0 labels; G19 labels finishes with floor / ceiling tags)
            alt = None
            for t in tag_types(doc, mode):
                if not is_keynote_type(t):
                    alt = t
                    break
            if alt is not None:
                notes.append(T(lang, "no_seed_alt", full_type_name(tag_type), full_type_name(alt)))
                tag_type = alt
            else:
                notes.append(T(lang, "no_seed"))
                tag_type = None

    ftypes =dict((nfc(type_name(t)), t) for t in finish_types(doc, mode, sc.get("prefix") or u""))
    if mode == "floor":   # a type outside the prefix may still be asked for by name
        for t in DB.FilteredElementCollector(doc).OfClass(DB.FloorType):
            ftypes.setdefault(nfc(type_name(t)), t)
    mdef = model_defaults(doc, mode)
    mvals = model_values(doc, mode) if mode == "ceiling" else {}
    storey = None
    if mode == "ceiling":
        try:
            storey = storey_height_mm(doc, doc.GetElement(eid(sc["level_id"])))
        except Exception:
            storey = None
    want_ids = set(str(i) for i in (cfg.get("room_ids") or []))
    types = dict((str(k), nfc(v)) for k, v in (cfg.get("types") or {}).items())
    offs = dict((str(k), v) for k, v in (cfg.get("offsets") or {}).items())
    band_ids = set(str(i) for i in (cfg.get("band_ids") or []))
    band_only = bool(band_ids) and not want_ids      # band asked for alone: no finish / label work

    report = {"view": sc["view"], "mode": mode, "level": sc["level"], "version": VERSION,
              "tag_type": full_type_name(tag_type) if tag_type is not None else u"",
              "made": [], "failed": [], "notes": notes,
              "skipped": [{"room": u"%s %s" % (s["number"], s["name"]), "id": s["id"], "reason": s["reason"]}
                          for s in sc["skipped"] if s.get("key") != "sk_small"],
              "labelled": 0, "built": 0, "banded": 0, "count": 0}

    # ---- wall band settings --------------------------------------------------
    bcfg = dict(BAND_DEFAULTS)
    bcfg.update(cfg.get("band") or {})
    band_rows = [r for r in sc["rows"] if r["key"] in band_ids]
    wtype = gstyle = None
    doors = []
    if band_rows:
        if not bcfg.get("wall") and not bcfg.get("line"):
            fail(T(lang, "band_kind"))
        if bcfg.get("wall"):
            wts = band_wall_types(doc)
            want = nfc(bcfg.get("wall_type") or u"")
            for t in wts:
                if not want or nfc(type_name(t)) == want:
                    wtype = t
                    break
            if wtype is None:
                fail(T(lang, "band_wtype", want))
        if bcfg.get("line"):
            styles = line_styles(doc)
            names = [s[0] for s in styles]
            want = bcfg.get("line_style") or default_line_style(names)
            for n, gs in styles:
                if n == want:
                    gstyle = gs
                    break
            if gstyle is None:
                fail(T(lang, "band_style", want))
        if bcfg.get("doors"):
            doors = door_list(doc, band_rows[0]["z"])

    # ---- decide per room ---------------------------------------------------
    todo = []
    for r in sc["rows"]:
        if band_only or (want_ids and r["key"] not in want_ids):
            continue
        if r["status"] == "labelled":
            continue
        if r["status"] == "finish":
            if tag_type is not None:
                todo.append((r, None, None))
            continue
        # no finish
        if not cfg.get("create"):
            continue
        tname = types.get(r["key"]) or nfc(cfg.get("type")) or u""
        label = row_label(r)
        if not tname:
            if want_ids:
                report["skipped"].append({"room": label, "id": r["key"], "reason": T(lang, "no_type")})
            continue
        if tname not in ftypes:
            report["skipped"].append({"room": label, "id": r["key"], "reason": T(lang, "type_missing", tname)})
            continue
        off = _num(offs.get(r["key"]))
        if off is None:
            off = _num(cfg.get("offset_mm"))
        if off is None:
            off = mdef.get(tname)
        if off is None:
            report["skipped"].append({"room": label, "id": r["key"], "reason": T(lang, "no_offset", tname)})
            continue
        if mode == "ceiling" and storey is not None:
            # never above the storey, whoever gave the height (typed, remembered, model default)
            off2, how = fit_height(tname, float(off), mvals, storey)
            if off2 is None:
                report["skipped"].append({"room": label, "id": r["key"],
                                          "reason": T(lang, "no_offset_fit", tname, int(round(float(off))),
                                                      int(round(storey)))})
                continue
            if how == "capped":
                msg = T(lang, "off_capped", tname, int(round(float(off))), int(round(storey)), int(round(off2)))
                if msg not in notes:
                    notes.append(msg)
            off = off2
        todo.append((r, ftypes[tname], off))
    if not todo and not band_rows:
        # 2026-11-06: say why when the chosen rooms were all refused (e.g. no height fits the storey)
        why = []
        for s in report["skipped"]:
            if want_ids and str(s.get("id")) not in want_ids:
                continue
            if s.get("reason") and s["reason"] not in why:
                why.append(s["reason"])
        fail(u"; ".join(why) if why else T(lang, "nothing"))
    placer = None
    if tag_type is not None and todo:
        # small rooms first: they have the fewest free spots
        todo.sort(key=lambda t: t[0].get("area_m2") or 0.0)
        try:
            placer = LabelPlacer(doc, view, sc["rows"], cfg)
        except Exception as e:      # placement is a nicety: fall back to the fixed offset
            notes.append(T(lang, "place_off", u"%s" % e))
            placer = None
    # ---- wall labels (v1.7): the skirting / wall finish built in this run, floor plans only ----
    wall_tag, wall_seed, wplacer = None, None, None
    if band_rows and cfg.get("wall_tag") and mode == "floor" and bcfg.get("wall"):
        wall_tag, wall_seed = resolve_wall_tag(doc, view, cfg.get("wall_tag"), cfg.get("seed_id"), lang, notes)
        if wall_tag is not None:
            try:
                wplacer = placer or LabelPlacer(doc, view, sc["rows"], cfg)
            except Exception as e:
                notes.append(T(lang, "place_off", u"%s" % e))
                wall_tag = None

    warnings = []
    stairs = None
    tg = DB.TransactionGroup(doc, u"AV Hoàn thiện phòng")
    tg.Start()
    try:
        for r, ftype, off in todo:
            label = row_label(r)
            level_id = eid(sc["level_id"])
            row_notes = []
            made = {"room": label, "id": r["key"], "space": r["space"], "finish_id": r["finish_id"], "type": r["finish_type"],
                    "built": False, "tag_id": None, "notes": row_notes}
            t = DB.Transaction(doc, u"Hoàn thiện %s" % label)
            sw = _warning_swallower(warnings)
            if sw is not None:
                opts = t.GetFailureHandlingOptions()
                opts.SetFailuresPreprocessor(sw)
                t.SetFailureHandlingOptions(opts)
            t.Start()
            try:
                if ftype is not None:
                    loops = curve_list(r["loops"]) if r.get("loops") else None
                    if loops is None:
                        t.RollBack()
                        report["skipped"].append({"room": label, "id": r["key"], "reason": T(lang, "no_loop")})
                        continue
                    mark = u"%s%s:%s" % (MARK, mode, (u"space:" + r["key"]) if r["space"] else r["key"])
                    removed = 0.0
                    regions = None
                    if mode == "floor" and cfg.get("cut_stairs"):
                        if stairs is None:          # read once per run, only when a floor is built
                            stairs = stair_footprints(doc, r["z"])
                        regions, removed = cut_stairs(r["loops"], r.get("polys"), stairs)
                    pieces = []
                    if regions:                     # stair left out: one floor per separate piece
                        for reg in regions:
                            pieces.append(DB.Floor.Create(doc, curve_list(reg), ftype.Id, level_id))
                    elif mode == "floor":
                        pieces.append(DB.Floor.Create(doc, loops, ftype.Id, level_id))
                    else:
                        pieces.append(DB.Ceiling.Create(doc, loops, ftype.Id, level_id))
                    bip_off = DB.BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM if mode == "floor" \
                        else DB.BuiltInParameter.CEILING_HEIGHTABOVELEVEL_PARAM
                    for pc in pieces:
                        pc.get_Parameter(bip_off).Set(float(off) / FT)
                        pc.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(mark)
                    el = pieces[0]
                    fref = DB.Reference(el)
                    doc.Regenerate()
                    if removed:
                        row_notes.append(T(lang, "stair_cut", removed, len(pieces)))
                        made["extra_ids"] = [iv(pc.Id) for pc in pieces[1:]]
                        # the label points at the room point: move it onto the floor if it now
                        # lies on the stair
                        lps = sketch_loops(doc, el)
                        if lps and not covers_loops(lps, r["x"], r["y"]):
                            spot = _point_on(lps)
                            if spot is not None:
                                r = dict(r, x=spot[0], y=spot[1])
                    made["finish_id"] = iv(el.Id)
                    made["type"] = type_name(ftype)
                    made["built"] = True
                    made["offset_mm"] = off
                    row_notes.append(T(lang, "made_" + mode, type_name(ftype), int(round(float(off)))))
                    fa = 0.0
                    for pc in pieces:
                        a = pc.get_Parameter(DB.BuiltInParameter.HOST_AREA_COMPUTED)
                        fa += a.AsDouble() * SQFT_TO_M2 if a is not None else 0.0
                    want = r["area_m2"] - removed       # room area minus the stair left out
                    if fa and want > 0:
                        diff = abs(fa - want) / want
                        made["area_m2"] = round(fa, 2)
                        if diff > float(cfg["area_tol"]):
                            row_notes.append(T(lang, "area_diff", fa, want, diff * 100))
                    kn = keynote_of(ftype)
                else:
                    # an existing finish: in the open model, or in a link (tagged through it)
                    el, fref = finish_ref(doc, r["finish_id"])
                    kn = r["keynote"]
                hidden = False
                if tag_type is not None and placer is not None:
                    try:
                        hidden = placer.visible(r) < (MIN_VISIBLE_COMMON if is_common(r, lang) else MIN_VISIBLE)
                    except Exception:
                        hidden = False
                    if hidden:
                        row_notes.append(T(lang, "lab_hidden"))
                        made["hidden"] = True
                if tag_type is not None and not hidden:
                    if not kn and is_keynote_type(tag_type):
                        row_notes.append(T(lang, "no_keynote", made["type"]))
                    st = DB.SubTransaction(doc)     # a failed label leaves no half-made tag behind
                    st.Start()
                    try:
                        if placer is not None:
                            tag = _new_label(doc, view, el, tag_type, r["x"], r["y"], r["z"], seed, fref)
                            how = placer.place(tag, r, fref, (iv(tag_type.Id), made["type"], kn))
                            made["placed"] = how
                            if how == "outside":
                                row_notes.append(T(lang, "lab_outside"))
                            elif how == "crowded":
                                row_notes.append(T(lang, "lab_crowded"))
                        else:
                            tag = _place_label(doc, view, el, tag_type, r["x"], r["y"], r["z"], cfg, seed, fref)
                        st.Commit()
                        made["tag_id"] = iv(tag.Id)
                        made["keynote"] = kn
                        row_notes.append(T(lang, "labelled", kn or u"-"))
                    except Exception as e:
                        if st.HasStarted() and not st.HasEnded():
                            st.RollBack()
                        row_notes.append(T(lang, "label_failed", u"%s" % e))
                t.Commit()
                if made["built"] or made["tag_id"]:
                    report["made"].append(made)
                    report["built"] += 1 if made["built"] else 0
                    report["labelled"] += 1 if made["tag_id"] else 0
                elif made.get("hidden"):   # neighbour's room at the crop edge: listed, not an error
                    report["skipped"].append({"room": label, "id": r["key"], "reason": T(lang, "lab_hidden")})
                else:                  # nothing made (e.g. the label failed): never drop a row silently
                    report["failed"].append({"room": label, "id": r["key"],
                                             "reason": u"; ".join(row_notes) or T(lang, "failed", u"?")})
            except Exception as e:
                if t.HasStarted() and not t.HasEnded():
                    t.RollBack()
                report["failed"].append({"room": label, "id": r["key"], "reason": T(lang, "failed", u"%s" % e)})
        # ---- wall bands (one transaction per room, same group = same Ctrl+Z) ----
        for r in band_rows:
            label = row_label(r)
            row_notes = []
            t = DB.Transaction(doc, u"Dải chân tường %s" % label)
            sw = _warning_swallower(warnings)
            if sw is not None:
                opts = t.GetFailureHandlingOptions()
                opts.SetFailuresPreprocessor(sw)
                t.SetFailureHandlingOptions(opts)
            t.Start()
            try:
                if not r.get("loops"):
                    t.RollBack()
                    report["skipped"].append({"room": label, "id": r["key"], "reason": T(lang, "no_loop")})
                    continue
                res = build_band(doc, view, r, eid(sc["level_id"]), bcfg, wtype, gstyle, doors, lang)
                if not res["walls"] and not res["lines"]:
                    t.RollBack()
                    report["skipped"].append({"room": label, "id": r["key"], "reason": T(lang, "band_none")})
                    continue
                if r.get("band"):
                    row_notes.append(T(lang, "band_exists"))
                if res["walls"]:
                    row_notes.append(T(lang, "made_band", type_name(wtype), res["walls"], res["m"],
                                       int(round(float(bcfg.get("height_mm") or 0)))))
                if res["lines"]:
                    row_notes.append(T(lang, "made_bandline", res["lines"], res["m_line"]))
                if res["doors"]:
                    row_notes.append(T(lang, "band_doors", res["doors"]))
                if res.get("unjoined"):
                    row_notes.append(T(lang, "band_unjoined", res["unjoined"]))
                wtag_id = None
                if wall_tag is not None and res.get("pieces"):
                    hidden = False
                    try:
                        hidden = wplacer.visible(r) < (MIN_VISIBLE_COMMON if is_common(r, lang) else MIN_VISIBLE)
                    except Exception:
                        hidden = False
                    if not hidden:
                        w, c = max(res["pieces"], key=lambda wc: wc[1].Length)
                        st = DB.SubTransaction(doc)   # a failed label leaves no half-made tag
                        st.Start()
                        try:
                            m = c.Evaluate(0.5, True)
                            tag = _new_label(doc, view, w, wall_tag, m.X, m.Y, m.Z, wall_seed, None)
                            wplacer.place_on_wall(tag, r, w, c, (iv(wall_tag.Id), u"wall", type_name(wtype)))
                            st.Commit()
                            wtag_id = iv(tag.Id)
                            row_notes.append(T(lang, "wall_labelled"))
                            # a wall tag shows the type's Type Mark (keynote tag: its Keynote); G19's
                            # WF_03_10 finish types have neither -> blank label, say so
                            bip = DB.BuiltInParameter.KEYNOTE_PARAM if is_keynote_type(wall_tag) \
                                else DB.BuiltInParameter.ALL_MODEL_TYPE_MARK
                            if not p_str(wtype, bip):
                                row_notes.append(T(lang, "wall_blank", type_name(wtype),
                                                   u"Keynote" if is_keynote_type(wall_tag) else u"Type Mark"))
                        except Exception as e:
                            if st.HasStarted() and not st.HasEnded():
                                st.RollBack()
                            row_notes.append(T(lang, "label_failed", u"%s" % e))
                t.Commit()
                report["labelled"] += 1 if wtag_id else 0
                report["made"].append({"room": label, "id": r["key"], "space": r["space"], "band": True,
                                       "finish_id": None, "type": type_name(wtype) if wtype is not None else u"",
                                       "built": False, "tag_id": wtag_id, "walls": res["walls"],
                                       "lines": res["lines"], "band_m": round(res["m"] or res["m_line"], 2),
                                       "doors": res["doors"], "notes": row_notes})
                report["banded"] += 1
            except Exception as e:
                if t.HasStarted() and not t.HasEnded():
                    t.RollBack()
                report["failed"].append({"room": label, "id": r["key"], "reason": T(lang, "failed", u"%s" % e)})
        report["count"] = len(report["made"])
        if report["count"]:
            tg.Assimilate()
        else:
            tg.RollBack()
    finally:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
    if warnings:
        report["notes"].extend(sorted(set(warnings)))
    return report


_swallower_cls = []


def _warning_swallower(collected):
    """Collect Revit warnings instead of pop-ups (IronPython only; on CPython .NET
    interface classes can only be registered once per Revit session)."""
    import sys
    if sys.platform != "cli":
        return None
    if not _swallower_cls:
        class _Swallow(DB.IFailuresPreprocessor):
            def __init__(self, sink):
                self.sink = sink

            def PreprocessFailures(self, fa):
                for f in fa.GetFailureMessages():
                    if f.GetSeverity() == DB.FailureSeverity.Warning:
                        try:
                            self.sink.append(f.GetDescriptionText())
                        except Exception:
                            pass
                        fa.DeleteWarning(f)
                return DB.FailureProcessingResult.Continue
        _swallower_cls.append(_Swallow)
    return _swallower_cls[0](collected)


# =============================================================================
# Many views at once (v1.4, user 2026-10-28: "like Dàn trang on many levels")
# =============================================================================
# The view open in the window is the REFERENCE: you set it up room by room as before. Every
# other ticked view (same kind of plan, any level) gets the same choices, room by room:
#   1. position: a room / space of the reference view at the same spot (typical floors);
#   2. name:     the reference room with the same "name for rules" (WC 1, WC-2 -> WC);
#   3. memory:   the type / band last used for that name (earlier runs);
#   else not matched: listed in the report, nothing built for it.
# Floors, ceilings and band walls belong to a level, not a view: a view whose level was already
# done in this batch is searched again first, so a room shown in two views gets one floor (and
# a label in each view). Everything runs in one TransactionGroup = one Ctrl+Z.
import re as _re

_TRAIL = _re.compile(u"[\\s\\-_.#/]*\\d+[a-zA-Z]?$", _re.UNICODE)
GUESS_TOKENS = (u"@stair", u"@lobby")
LOBBY_GAP_MM = 600.0       # a space within this distance of a lift shaft = lift lobby (a guess)


def rule_name(name):
    """'WC 1' / 'WC-2' / 'Phòng ngủ 3' -> 'WC' / 'WC' / 'Phòng ngủ' (a name that is only a
    number stays as it is)."""
    s = nfc(name or u"").strip()
    t = _TRAIL.sub(u"", s).strip()
    return t or s


def rule_key(text):
    """Key of a name for rules: no accents, signs, spaces or trailing numbers, lower case. The
    auto names 'Stair' / 'Cầu thang' (both languages) give the same token."""
    if not text:
        return u""
    k = _plain(rule_name(text))
    for tok in GUESS_TOKENS:
        for lang in ("en", "vi"):
            if k == _plain(T(lang, "g_" + tok[1:])):
                return tok
    return k


def auto_name(r, lang="en"):
    """(text, key) proposed for a row: rooms = their name without the trailing number; spaces =
    the guess from guess_names() (linked room name, stair, lift lobby) or ('', '')."""
    if not r.get("space"):
        n = rule_name(r.get("name"))
        return n, rule_key(n)
    g = r.get("guess")
    if not g:
        return u"", u""
    if g[0] == u"link":
        n = rule_name(g[1])
        return n, rule_key(n)
    return T(lang, "g_" + g[0][1:]), g[0]


# Common areas (v1.7, user 2026-11-03: "label corridor"): cut by the view edge they still get a
# label (a core plan shows only part of the corridor), unlike the next apartment's rooms.
COMMON_WORDS = (u"hanhlang", u"sanh", u"lobby", u"corridor", u"hallway", u"khuvucchung",
                u"buongthang", u"thangbo", u"loithang", u"cauthang", u"stair")
COMMON_NUMBERS = (u"chung",)       # G19 room numbers 'CHUNG-07', 'CHUNG-15'
MIN_VISIBLE_COMMON = 0.05          # a common area needs only a bit of it in the view


def is_common(r, lang="en"):
    """True for corridors, lobbies, common areas and stair halls (by room name, room number, or the
    guess for a space without a room: lift lobby / stair)."""
    num = _plain(r.get("number") or u"")
    for w in COMMON_NUMBERS:
        if num.startswith(w):
            return True
    text, key = auto_name(r, lang)
    if key in GUESS_TOKENS:
        return True
    for s in (_plain(r.get("name") or u""), _plain(text or u"")):
        for w in COMMON_WORDS:
            if w in s:
                return True
    return False


def typed_name(names, r, level_id):
    """Name for rules the user typed earlier (kept by the window, never in the model):
    names = {"r:<room id>": name, "s:<level id>": [[x, y, name], ...]}. None if none."""
    if not names:
        return None
    if not r.get("space"):
        return names.get(u"r:%s" % r["key"])
    if r.get("polys"):
        for item in names.get(u"s:%s" % level_id) or []:
            try:
                if covers_loops(r["polys"], float(item[0]), float(item[1])):
                    return item[2]
            except Exception:
                continue
    return None


def _box(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def guess_names(doc, rows, shaft_rows=None):
    """Sets r["guess"] on spaces without a Room: ('link', name) = a room of a linked model at
    the space's point; ('@stair', None) = a stair stands in it; ('@lobby', None) = next to a
    lift shaft (within LOBBY_GAP_MM). A suggestion only; the user can type another name."""
    sp = [r for r in rows if r.get("space") and r.get("polys")]
    if not sp:
        return
    links = []
    for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        try:
            ld = li.GetLinkDocument()
            if ld is not None:
                links.append((ld, li.GetTotalTransform().Inverse))
        except Exception:
            continue
    stairs = None
    lifts = [_box(s["outline"]) for s in (shaft_rows or [])
             if s.get("key") == "sk_shaft_lift" and s.get("outline")]
    pad = LOBBY_GAP_MM / FT
    for r in sp:
        g = None
        for ld, inv in links:
            try:
                rm = ld.GetRoomAtPoint(inv.OfPoint(DB.XYZ(r["x"], r["y"], r["z"] + 1.0)))
            except Exception:
                rm = None
            if rm is not None:
                nm = p_str(rm, DB.BuiltInParameter.ROOM_NAME)
                if nm:
                    g = (u"link", nm)
                    break
        if g is None:
            if stairs is None:
                try:
                    stairs = stair_footprints(doc, r["z"])
                except Exception:
                    stairs = []
            for loop, b in stairs:
                if covers_loops(r["polys"], (b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0):
                    g = (u"@stair", None)
                    break
        if g is None and lifts:
            x0, y0, x1, y1 = _box(r["polys"][0])
            for (a0, b0, a1, b1) in lifts:
                if not (a0 > x1 + pad or a1 < x0 - pad or b0 > y1 + pad or b1 < y0 - pad):
                    g = (u"@lobby", None)
                    break
        r["guess"] = g


def _match(r, rkey, refs, by_key, memory):
    """(reference choice, how) for a row of another view; how = 'position' | 'name' | 'memory'."""
    if r.get("polys"):
        for f in refs:
            if f.get("polys") and covers_loops(f["polys"], r["x"], r["y"]) and \
                    covers_loops(r["polys"], f["x"], f["y"]):
                return f, "position"
    if rkey and rkey in by_key:
        return by_key[rkey], "name"
    if rkey and memory:
        t = (memory.get("types") or {}).get(rkey)
        b = (memory.get("bands") or {}).get(rkey)
        if t or b:
            return {"want": bool(t), "type": t, "val": (memory.get("vals") or {}).get(t),
                    "band": bool(b)}, "memory"
    return None, None


def inputs_for(scan_result, refs, memory, base, banded=None, lang="en", names=None):
    """Inputs for run() on another view, from the reference choices.
    refs: [{"x", "y", "polys", "key" (rule key), "want", "type", "val", "band"}] of the reference
    view; memory: {"types": {rule key: type}, "vals": {type: mm}, "bands": {rule key: bool}};
    base: the shared inputs (lang, create, label, tag_type, leader, tag_offset_mm, band, ...);
    banded: [polys] already given a band on this level in this batch;
    names: names for rules typed by the user (see typed_name), else the auto names.
    Returns (inputs or None when nothing to do, info {label, build, band, unmatched, by})."""
    by_key = {}
    for f in refs:
        k = f.get("key")
        if k and (k not in by_key or (f.get("want") and not by_key[k].get("want"))):
            by_key[k] = f
    room_ids, types, offs, band_ids = [], {}, {}, []
    info = {"label": 0, "build": 0, "band": 0, "unmatched": [],
            "by": {"position": 0, "name": 0, "memory": 0}}
    floor = scan_result.get("mode") == "floor"
    band_on = bool(base.get("band"))
    for r in scan_result["rows"]:
        typed = typed_name(names, r, scan_result.get("level_id"))
        rkey = rule_key(typed) if typed is not None else auto_name(r, lang)[1]
        f, how = _match(r, rkey, refs, by_key, memory)
        if how:
            info["by"][how] += 1
        if r["status"] == "finish":
            # same default as the window: finishes are labelled unless the reference says no
            if base.get("label", True) and (f is None or f.get("want")):
                room_ids.append(r["key"])
                info["label"] += 1
        elif r["status"] == "none" and base.get("create", True):
            if f is None:
                info["unmatched"].append(row_label(r))
            elif f.get("want") and f.get("type"):
                room_ids.append(r["key"])
                types[r["key"]] = f["type"]
                if f.get("val") is not None:
                    offs[r["key"]] = f["val"]
                info["build"] += 1
        if floor and band_on and f is not None and f.get("band") and r.get("loops") and \
                not r.get("band"):
            done = False
            for polys in banded or []:
                if covers_loops(polys, r["x"], r["y"]):
                    done = True
                    break
            if not done:
                band_ids.append(r["key"])
                info["band"] += 1
    if not room_ids and not band_ids:
        return None, info
    inp = dict(base)
    inp.update({"view_id": scan_result["view_id"], "room_ids": room_ids, "types": types,
                "offsets": offs, "band_ids": band_ids})
    return inp, info


def plan_views(doc, mode, exclude_id=None):
    """Plans of that kind (floor / ceiling) that the tool can work on, lowest level first:
    [{"id", "name", "level", "level_id", "elev"}]. Templates and plans without a level left out."""
    want = DB.ViewType.FloorPlan if mode == "floor" else DB.ViewType.CeilingPlan
    out = []
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
        try:
            if v.IsTemplate or v.ViewType != want or v.GenLevel is None:
                continue
            if exclude_id is not None and iv(v.Id) == int(exclude_id):
                continue
            out.append({"id": iv(v.Id), "name": nfc(v.Name), "level": nfc(v.GenLevel.Name),
                        "level_id": iv(v.GenLevel.Id), "elev": v.GenLevel.Elevation})
        except Exception:
            continue
    out.sort(key=lambda d: (d["elev"], d["name"]))
    return out


def run_many(doc, uidoc, jobs, lang="en", progress=None):
    """Several views in ONE TransactionGroup (one Ctrl+Z). jobs, the reference view first:
      {"view_id", "scan": scan or None, "inputs": {...}}             fixed inputs (reference view)
      {"view_id", "scan": scan or None, "split": [...], "prefix",     derived with inputs_for()
       "refs": [...], "memory": {...}, "base": {...}}
    progress(i, n, view name) returning False cancels: everything is undone.
    Returns {"cancelled": bool, "views": [{"view", "view_id", "report", "info", "error"}]}."""
    out = {"cancelled": False, "views": []}
    touched = set()          # levels where this batch already built something
    banded = {}              # level id -> [polys] given a band in this batch
    seed_id = None           # first element keynote placed in this batch (copied into views without one)
    tg = DB.TransactionGroup(doc, u"AV Hoàn thiện phòng (%d)" % len(jobs))
    tg.Start()
    try:
        for i, job in enumerate(jobs):
            view = doc.GetElement(eid(job["view_id"]))
            name = view.Name if view is not None else u"%s" % job["view_id"]
            if progress is not None and progress(i, len(jobs), name) is False:
                out["cancelled"] = True
                tg.RollBack()
                return out
            entry = {"view": name, "view_id": job["view_id"], "report": None, "info": None, "error": None}
            out["views"].append(entry)
            try:
                if view is None or view.GenLevel is None:
                    raise Exception(T(lang, "bad_view", name))
                lvl = iv(view.GenLevel.Id)
                sc = job.get("scan")
                if sc is None or lvl in touched:
                    # search again: what earlier views of this level built now counts as there
                    sc = scan(doc, view, lang, job.get("prefix") or (sc or {}).get("prefix") or u"auto",
                              True, DEFAULTS["min_space_m2"], [tuple(l) for l in (job.get("split") or [])])
                if "inputs" in job:
                    inp = dict(job["inputs"])
                else:
                    inp, info = inputs_for(sc, job["refs"], job.get("memory"), job["base"],
                                           banded.get(lvl), lang, job.get("names"))
                    entry["info"] = info
                    if inp is None:
                        entry["error"] = T(lang, "nothing_view")
                        continue
                if seed_id is not None and not inp.get("seed_id"):
                    inp["seed_id"] = seed_id
                rep = run(doc, uidoc, inp, sc)
                entry["report"] = rep
                if entry["info"] and entry["info"]["unmatched"]:
                    un = entry["info"]["unmatched"]
                    rep["notes"].append(T(lang, "no_match", len(un), u", ".join(un[:20])))
                if rep["count"]:
                    touched.add(lvl)
                keys = set()
                for m in rep["made"]:
                    if m.get("band"):
                        keys.add(m["id"])
                    if seed_id is None and m.get("tag_id") and m.get("keynote"):
                        seed_id = m["tag_id"]
                for r in sc["rows"]:
                    if r["key"] in keys and r.get("polys"):
                        banded.setdefault(lvl, []).append(r["polys"])
            except Exception as e:
                entry["error"] = u"%s" % e
        made = [e for e in out["views"] if e["report"] and e["report"]["count"]]
        if made:
            tg.Assimilate()
        else:
            tg.RollBack()
    finally:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
    return out


# =============================================================================
# Room standards (v1.5, user 2026-10-28: "stage 1 = room standards with their finishes,
# stage 2 = which type each room is in each view (auto too), stage 3 = labels")
# =============================================================================
# A room standard = a room type and its finishes, all optional:
#   {"name": "WC", "words": "vệ sinh, toilet",            # extra names for the auto mode
#    "floor":   {"type": "FA_FF_...", "offset_mm": -30},
#    "ceiling": {"type": "...", "height_mm": 2700},
#    "skirt":   {"type": <wall type>, "height_mm": 100, "base_mm": 0, "offset_mm": 0},
#    "wall":    {"type": <wall type>, "height_mm": 2700, "to_ceiling": True, "base_mm": 0, "offset_mm": 0}}
# Skirting and wall finish are thin walls along the room's walls and columns (the band method:
# doors left free, joined to each other only, not room bounding); Comments marks
# "agent:roomfinish:band:<room>" / "agent:roomfinish:wallfin:<room>".
STD_ITEMS = ("floor", "ceiling", "skirt", "wall")


def std_keys(std):
    """Name keys a standard answers to in the auto mode: its name and its extra words."""
    out = []
    for w in [std.get("name") or u""] + (std.get("words") or u"").replace(u";", u",").split(u","):
        k = rule_key(w.strip())
        if k and k not in out:
            out.append(k)
    return out


def auto_assign(scan_result, standards, placed=None, memory=None, names=None, lang="en"):
    """{row key: (standard name, how)} for the rows of a view; how =
      'position': a room / space at the same spot already has a type (placed: [{"x", "y",
                   "polys", "std"}] from the other views, any level: typical floors);
      'name':     its name for rules is a standard's name or word ('wcchung' also matches 'wc':
                   the longest word contained wins);
      'memory':   {rule key: standard name} from earlier runs."""
    names_ok = set([s.get("name") for s in standards if s.get("name")])
    words = []
    for s in standards:
        for k in std_keys(s):
            words.append((k, s["name"]))
    words.sort(key=lambda w: -len(w[0]))
    out = {}
    for r in scan_result["rows"]:
        typed = typed_name(names, r, scan_result.get("level_id"))
        rk = rule_key(typed) if typed is not None else auto_name(r, lang)[1]
        hit = None
        if r.get("polys"):
            for p in placed or []:
                if p.get("std") in names_ok and p.get("polys") and \
                        covers_loops(p["polys"], r["x"], r["y"]) and covers_loops(r["polys"], p["x"], p["y"]):
                    hit = (p["std"], "position")
                    break
        if hit is None and rk:
            for k, sn in words:
                if k == rk:
                    hit = (sn, "name")
                    break
            if hit is None:
                for k, sn in words:
                    if len(k) >= 2 and not k.startswith(u"@") and k in rk:
                        hit = (sn, "name")
                        break
        if hit is None and rk and memory and memory.get(rk) in names_ok:
            hit = (memory[rk], "memory")
        if hit is not None:
            out[r["key"]] = hit
    return out


def _grid_in(polys, n=5):
    """n x n points of the outer loop's box that lie inside the room (holes excluded)."""
    if not polys:
        return []
    x0, y0, x1, y1 = _box(polys[0])
    pts = []
    for i in range(n):
        for j in range(n):
            x = x0 + (x1 - x0) * (i + 0.5) / n
            y = y0 + (y1 - y0) * (j + 0.5) / n
            if covers_loops(polys, x, y):
                pts.append((x, y))
    return pts


def restatus(doc, scan_result, mode, prefix):
    """Copy of a scan for the OTHER kind of finish (ceilings in a floor plan or the reverse):
    same rooms and outlines, finish found again for `mode`. Never labelled (labels belong to
    the views of that kind)."""
    level = doc.GetElement(eid(scan_result["level_id"]))
    if (prefix or u"").strip().lower() == u"auto":
        prefix = auto_prefix(doc)
    cands = _finish_candidates(doc, level, mode, prefix)
    rows = []
    for r in scan_result["rows"]:
        n = dict(r)
        n.update({"finish_id": None, "finish_link": u"", "finish_type": u"", "keynote": u"", "labelled": False,
                  "cover_pct": None, "status": "none"})
        hit = _hit(doc, cands, mode, r["x"], r["y"], r["z"])
        if hit is None and r.get("polys"):
            x0, y0, x1, y1 = _box(r["polys"][0])
            near = [c for c in cands if not (c["bb"].Max.X < x0 or c["bb"].Min.X > x1 or
                                             c["bb"].Max.Y < y0 or c["bb"].Min.Y > y1)]
            pts = _grid_in(r["polys"])
            best, bn = None, 0
            for c in near:
                k = 0
                for (x, y) in pts:
                    if _hit(doc, [c], mode, x, y, r["z"]) is not None:
                        k += 1
                if k > bn:
                    best, bn = c, k
            if best is not None and pts and float(bn) / len(pts) >= MIN_COVER:
                hit = best
                n["cover_pct"] = int(round(100.0 * bn / len(pts)))
        if hit is not None:
            n["finish_id"] = cand_id(hit)
            n["finish_link"] = _link_name(hit)
            n["finish_type"] = type_name(hit["type"])
            n["keynote"] = keynote_of(hit["type"])
            n["status"] = "finish"
        rows.append(n)
    out = dict(scan_result)
    out.update({"mode": mode, "rows": rows, "skipped": [], "notes": [], "warn": [], "prefix": prefix})
    return out


def band_points(doc, level, kind):
    """Mid points (x, y) of the band / wall finish walls this tool made on the level: a room
    with one inside already has that item (spaces too, whose S numbers change)."""
    out = []
    start = MARK + kind + u":"
    for w in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Walls) \
            .WhereElementIsNotElementType().WherePasses(DB.ElementLevelFilter(level.Id)):
        if not p_str(w, DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).startswith(start):
            continue
        lc = w.Location
        if isinstance(lc, DB.LocationCurve):
            m = lc.Curve.Evaluate(0.5, True)
            out.append((m.X, m.Y))
    return out


def _has_point(polys, pts):
    for (x, y) in pts:
        if covers_loops(polys, x, y):
            return True
    return False


def plan_for(scan_result, assign, standards, label=True, label_existing=True):
    """What run_standards would do in one view (no Revit call; for the window's summary):
    {"floor": n to build, "ceiling": n (only the view's own kind is known here), "skirt",
     "wall", "label": n}."""
    stds = dict((s.get("name"), s) for s in standards)
    mode = scan_result.get("mode")
    out = {"floor": 0, "ceiling": 0, "skirt": 0, "wall": 0, "label": 0, "typed": 0}
    for r in scan_result["rows"]:
        std = stds.get(assign.get(r["key"]))
        if std is not None:
            out["typed"] += 1
        item = (std or {}).get(mode)
        if r["status"] == "none" and item and item.get("type"):
            out[mode] += 1
            if label:
                out["label"] += 1
        elif r["status"] == "finish" and label and (std is not None or label_existing):
            out["label"] += 1
        if std is not None and mode == "floor" and r.get("loops"):
            for k in ("skirt", "wall"):
                if (std.get(k) or {}).get("type"):
                    out[k] += 1
    return out


def run_standards(doc, uidoc, jobs, standards, annot, ctx=None, lang="en", progress=None):
    """Build the finishes of each room's standard in many views, ONE TransactionGroup (one Ctrl+Z).
    jobs: [{"view_id", "scan" or None, "split": [...], "assign": {row key: standard name} for
            that scan, "placed": [{"x", "y", "polys", "std"}] (the same as positions), "auto": bool}]
    annot: {"label", "label_existing", "tag_floor", "tag_ceiling", "leader", "tag_offset_mm",
            "line", "line_style", "prefix", "tag_wall" ("" = no wall labels), "lab_skirt", "lab_wallfin"}
    ctx: {"placed": all positions with a type (auto mode), "memory": {rule key: std}, "names": {...}}
    Per view: floors AND ceilings of the standard are built when missing (whatever the view kind;
    a room already having one is left alone), skirting and wall finish when the room has none
    yet; labels only in views of their kind. A view whose level was already built in this batch
    is searched again first (a room in two views gets one floor). progress(i, n, name) -> False
    cancels: everything is undone.
    Returns {"cancelled", "views": [{"view", "view_id", "reports": [...], "counts": {...}, "error"}]}."""
    ctx = ctx or {}
    stds = dict((s.get("name"), s) for s in standards if s.get("name"))
    prefix = annot.get("prefix") or u"auto"
    out = {"cancelled": False, "views": []}
    touched = set()
    seed_id = None
    tg = DB.TransactionGroup(doc, u"AV Hoàn thiện phòng (%d)" % len(jobs))
    tg.Start()
    try:
        for i, job in enumerate(jobs):
            view = doc.GetElement(eid(job["view_id"]))
            name = view.Name if view is not None else u"%s" % job["view_id"]
            if progress is not None and progress(i, len(jobs), name) is False:
                out["cancelled"] = True
                tg.RollBack()
                return out
            counts = {"floor": 0, "ceiling": 0, "skirt": 0, "wall": 0, "label": 0}
            entry = {"view": name, "view_id": job["view_id"], "reports": [], "counts": counts,
                     "error": None, "notes": []}
            out["views"].append(entry)
            try:
                if view is None or view.GenLevel is None or mode_of(view) is None:
                    raise Exception(T(lang, "bad_view", name))
                level = view.GenLevel
                lvl = iv(level.Id)
                sc = job.get("scan")
                fresh = sc is None or lvl in touched
                if fresh:
                    sc = scan(doc, view, lang, prefix, True, DEFAULTS["min_space_m2"],
                              [tuple(l) for l in (job.get("split") or [])])
                # which standard each room of THIS scan gets
                assign = {}
                if not fresh and job.get("assign") is not None:
                    assign = dict(job["assign"])
                else:
                    for r in sc["rows"]:
                        if not r.get("polys"):
                            continue
                        for p in job.get("placed") or []:
                            if p.get("polys") and covers_loops(p["polys"], r["x"], r["y"]) and \
                                    covers_loops(r["polys"], p["x"], p["y"]):
                                assign[r["key"]] = p["std"]
                                break
                if job.get("auto"):
                    got = auto_assign(sc, standards, ctx.get("placed"), ctx.get("memory"),
                                      ctx.get("names"), lang)
                    for k, (sn, how) in got.items():
                        assign.setdefault(k, sn)
                vmode = sc["mode"]
                # ---- floors and ceilings -------------------------------------------
                for kind in ("floor", "ceiling"):
                    s = sc if kind == vmode else restatus(doc, sc, kind, prefix)
                    lab = kind == vmode and bool(annot.get("label"))
                    room_ids, types, offs = [], {}, {}
                    for r in s["rows"]:
                        std = stds.get(assign.get(r["key"]))
                        item = (std or {}).get(kind) or {}
                        if r["status"] == "none" and item.get("type"):
                            room_ids.append(r["key"])
                            types[r["key"]] = item["type"]
                            v = item.get("offset_mm" if kind == "floor" else "height_mm")
                            if v is not None:
                                offs[r["key"]] = v
                        elif r["status"] == "finish" and lab and (std is not None or annot.get("label_existing")):
                            room_ids.append(r["key"])
                    if not room_ids:
                        continue
                    inp = {"lang": lang, "view_id": job["view_id"], "room_ids": room_ids, "types": types,
                           "offsets": offs, "create": True, "label": lab,
                           "tag_type": annot.get("tag_" + kind) or u"", "leader": leader_mode(annot.get("leader", "auto")),
                           "tag_offset_mm": float(annot.get("tag_offset_mm") or DEFAULTS["tag_offset_mm"]),
                           "type_prefix": prefix, "seed_id": seed_id}
                    try:
                        rep = run(doc, uidoc, inp, s)
                    except Exception as e:
                        entry["notes"].append(u"%s: %s" % (kind, e))
                        continue
                    entry["reports"].append(rep)
                    counts[kind] += rep["built"]
                    counts["label"] += rep["labelled"]
                    for m in rep["made"]:
                        if seed_id is None and m.get("tag_id") and m.get("keynote"):
                            seed_id = m["tag_id"]
                    if rep["count"]:
                        touched.add(lvl)
                # ---- skirting and wall finish (thin walls, floor + ceiling plans alike) ----
                for kind, key in ((u"band", "skirt"), (u"wallfin", "wall")):
                    done = band_points(doc, level, kind)
                    groups = {}
                    for r in sc["rows"]:
                        sn = assign.get(r["key"])
                        item = (stds.get(sn) or {}).get(key) or {}
                        if not item.get("type") or not r.get("loops") or not r.get("polys"):
                            continue
                        if _has_point(r["polys"], done):
                            continue
                        groups.setdefault(sn, []).append(r["key"])
                    for sn in sorted(groups.keys()):
                        std = stds[sn]
                        item = std[key]
                        base = float(item.get("base_mm") or 0.0)
                        h = item.get("height_mm")
                        if key == "wall" and item.get("to_ceiling") and (std.get("ceiling") or {}).get("height_mm"):
                            h = float(std["ceiling"]["height_mm"]) - base
                        bcfg = {"kind": kind, "wall": True,
                                "line": key == "skirt" and bool(annot.get("line")) and vmode == "floor",
                                "wall_type": item["type"], "height_mm": float(h or BAND_DEFAULTS["height_mm"]),
                                "base_mm": base, "offset_mm": float(item.get("offset_mm") or 0.0),
                                "line_style": annot.get("line_style") or u"", "doors": True, "columns": True}
                        wall_lab = vmode == "floor" and annot.get("label") and annot.get("tag_wall") and \
                            annot.get("lab_skirt" if key == "skirt" else "lab_wallfin")
                        inp = {"lang": lang, "view_id": job["view_id"], "room_ids": [], "band_ids": groups[sn],
                               "band": bcfg, "create": False, "label": False, "type_prefix": prefix,
                               "wall_tag": annot.get("tag_wall") if wall_lab else u"",
                               "leader": leader_mode(annot.get("leader", "auto")),
                               "tag_offset_mm": float(annot.get("tag_offset_mm") or DEFAULTS["tag_offset_mm"]),
                               "seed_id": seed_id}
                        try:
                            rep = run(doc, uidoc, inp, sc)
                        except Exception as e:
                            entry["notes"].append(u"%s %s: %s" % (sn, key, e))
                            continue
                        entry["reports"].append(rep)
                        counts[key] += rep.get("banded", 0)
                        counts["label"] += rep.get("labelled", 0)
                        if rep["count"]:
                            touched.add(lvl)
            except Exception as e:
                entry["error"] = u"%s" % e
        made = [e for e in out["views"] if [r for r in e["reports"] if r["count"]]]
        if made:
            tg.Assimilate()
        else:
            tg.RollBack()
    finally:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
    return out
