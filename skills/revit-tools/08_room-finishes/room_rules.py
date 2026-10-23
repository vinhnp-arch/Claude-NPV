# -*- coding: utf-8 -*-
"""
Room finishes rules: THE ONLY FILE YOU NEED TO EDIT.

Used by 01_classify_rooms.py (read-only) and 02_build_finishes.py (modifies the model).
Loaded through the pyRevit agent's `workspace` folder, so edits apply on the next run.

Three parts:
  1. SIGNATURES:   furniture family-name keyword -> room type + weight (how rooms are recognised)
  2. COMBOS:       several room types found in one room -> one combined type (open-plan rooms)
  3. FINISH_RULES: room type -> floor type, floor offset, ceiling type, ceiling height
  4. CEILING_TYPES: company AV_ ceiling types to create if missing

Values marked PENDING ("[Chờ bổ sung]") must be filled by the user.
The build script refuses to build any room type whose rule is still PENDING.
"""

PENDING = u"[Chờ bổ sung]"

# ---------------------------------------------------------------------------
# 0. Room types: id -> (Vietnamese name, English name)
# ---------------------------------------------------------------------------
ROOM_TYPES = {
    "bedroom":   (u"Phòng ngủ", "Bedroom"),
    "wc":        (u"Vệ sinh", "Toilet / bathroom"),
    "kitchen":   (u"Bếp", "Kitchen"),
    "dining":    (u"Phòng ăn", "Dining"),
    "living":    (u"Phòng khách", "Living room"),
    "laundry":   (u"Lôgia giặt phơi", "Laundry loggia"),
    "entry":     (u"Sảnh / lối vào", "Entry"),
    "logia":     (u"Lôgia", "Loggia / balcony"),          # user, SAPA check 2026-10-21
    "changing":  (u"Phòng thay đồ", "Changing room"),     # user, SAPA check 2026-10-21
    "skip":      (u"Bỏ qua", "Skip (no finishes)"),
    # combined (open-plan) types, produced by COMBOS below
    "living_dining_kitchen": (u"Khách + Ăn + Bếp", "Living + dining + kitchen"),
    "living_dining":         (u"Khách + Ăn", "Living + dining"),
    "dining_kitchen":        (u"Ăn + Bếp", "Dining + kitchen"),
    "living_kitchen":        (u"Khách + Bếp", "Living + kitchen"),
    # no recognisable furniture
    "unknown":   (u"Không xác định", "Unknown"),
}

# ---------------------------------------------------------------------------
# 1. Furniture signatures
#    keyword: matched against the FAMILY name, case-insensitive, accents AND spaces /
#             punctuation ignored ("contains"): "BanAn" matches "BanAn_4" and "M_Ban an 4",
#             "VachKinhTam" matches "AV-Vách Kính Tắm Một Mặt@".
#    weight:  how strongly the item points to that room type.
#             A type counts as PRESENT in a room when its total score >= PRESENT_SCORE.
#    Draft weights by Claude: Cần xác nhận lại (adjust after classify runs)
#    "[T]" = company template family, "[S]" = seen in TT.SAPA-A-Hotel-Typical (2026-10-21)
# ---------------------------------------------------------------------------
SIGNATURES = [
    # keyword,        room type,  weight
    ("Giuong",        "bedroom",  10),   # bed [T] GiuongNgu, [S] M_Giuong 2x2m / 1.1x2m / tang / don
    ("TabDauGiuong",  "bedroom",   5),   # bedside table [T] (also matches "Giuong")
    ("TuAo",          "bedroom",   3),   # wardrobe [T]
    ("BanHoc",        "bedroom",   2),   # study desk [T]
    ("BanLamViec",    "bedroom",   2),   # work desk [S] M_Ban lam viec, M_TV-Ban lam viec

    ("Shower",        "wc",       10),   # [T] Shower, [S] Shower.Fixture-Delta, IR_Shower, ADA_Shower_Seat
    ("VachTamKinh",   "wc",       10),   # glass shower screen [T]
    ("VachKinhTam",   "wc",       10),   # glass shower screen [S] AV-Vách Kính Tắm Một Mặt
    ("BonCau",        "wc",       10),   # toilet bowl
    ("Toilet",        "wc",       10),   # toilet bowl [S] COTTO Toilet One Piece
    ("LVFWC",         "wc",       10),   # toilet [S] LVF-WC-043 (Cần xác nhận lại)
    ("LoGiay",        "wc",        8),   # toilet paper holder [T]
    ("Lavabo",        "wc",        6),   # washbasin [T]
    ("WashStand",     "wc",        6),   # washbasin cabinet [S] IR_WashStand_Single
    ("ThanhVatKhan",  "wc",        3),   # towel rail [T]
    ("TayVinTam",     "wc",        3),   # shower grab bar [S] AV-Tay vin tam
    ("MocAo",         "wc",        2),   # robe hook [T]
    ("Mirror",        "wc",        1),   # mirror [S] IR_Mirror_02
    ("PheuThuSan",    "wc",        1),   # floor drain [T] (also in loggias)
    ("FloorDrain",    "wc",        1),   # floor drain [S] HAFELE FLOOR DRAIN
    ("ThoatSan",      "wc",        1),   # floor drain [S] AV_Thoatsan

    ("Bep",           "kitchen",  10),   # cooker / kitchen unit [T] BepChuL, BepThang, BepDon, Bep_2d; [S] M_Bep KS
    ("TuLanh",        "kitchen",   6),   # fridge [T]
    ("ChauRuaDoi",    "kitchen",   5),   # double sink [T]
    ("VoiRua",        "kitchen",   5),   # tap [T]

    ("BanAn",         "dining",    8),   # dining table [T] BanAn_4/6, [S] M_Ban an 4

    ("Sofa",          "living",    5),   # any sofa / armchair [S] M_Sofa Loai 1, M_Sofa Don 1/2
    ("SofaThang",     "living",    5),   # 3-seat sofa [T] (+5 from "Sofa" = 10)
    ("BanTra",        "living",    5),   # coffee table [T]
    ("KeTV",          "living",    5),   # TV unit [T]
    ("Tivi",          "living",    5),   # TV [S] M_Tivi

    ("MayGiat",       "laundry",   8),   # washing machine [T]
    ("PheuThuSan",    "laundry",   1),
    ("FloorDrain",    "laundry",   1),
    ("ThoatSan",      "laundry",   1),

    ("TuGiay",        "entry",     3),   # shoe cabinet [T]
]

# Spaces found without Room elements (03_detect_spaces.py) smaller than this are
# wall gaps / shafts: kept in the data but not marked or built. Draft value, Cần xác nhận lại.
MIN_SPACE_AREA_M2 = 1.0

# Learned from the user's corrections (SAPA Tầng 2, 2026-10-21): a small space whose only
# evidence is weak "living" (a lone armchair) is a loggia / balcony.
# (from type, status must be weak, max area m2) -> new type
SMALL_SPACE_RULES = [
    ("living", 8.0, "logia"),
]

# A room type is "present" in a room when its score reaches this value.
# 8 = roughly one key item (bed, shower, cooker, sofa, dining table, washing machine).
PRESENT_SCORE = 8

# ---------------------------------------------------------------------------
# 2. Combined types: set of PRESENT types -> resulting type
#    Exact match first; otherwise the largest combo fully contained in the present set.
#    Present types left over are reported as "Cần xác nhận lại".
# ---------------------------------------------------------------------------
COMBOS = [
    ({"living", "dining", "kitchen"}, "living_dining_kitchen"),
    ({"living", "dining"},            "living_dining"),
    ({"dining", "kitchen"},           "dining_kitchen"),
    ({"living", "kitchen"},           "living_kitchen"),
    ({"wc", "laundry"},               "wc"),        # WC with washing machine
    ({"bedroom", "entry"},            "bedroom"),   # shoe cabinet in a bedroom
]

# ---------------------------------------------------------------------------
# 3. Finish rules per room type (TO BE GIVEN BY THE USER)
#    floor_type:        an existing floor type name, e.g. "FA_FF_M40-TL10_Ceramic600x600_MauSang"
#    floor_offset_mm:   height of the floor TOP above the room's level (e.g. 0)
#    ceiling_type:      an existing ceiling type name, or one defined in CEILING_TYPES below
#    ceiling_height_mm: ceiling height above the room's level
#    Use None for floor_type or ceiling_type to NOT build that element for this room type.
# ---------------------------------------------------------------------------
def _pending():
    return {"floor_type": PENDING, "floor_offset_mm": PENDING,
            "ceiling_type": PENDING, "ceiling_height_mm": PENDING}

FINISH_RULES = {
    "bedroom":               _pending(),
    "wc":                    _pending(),
    "kitchen":               _pending(),
    "dining":                _pending(),
    "living":                _pending(),
    "laundry":               _pending(),
    "entry":                 _pending(),
    "logia":                 _pending(),
    "changing":              _pending(),
    "skip": {"floor_type": None, "floor_offset_mm": 0, "ceiling_type": None, "ceiling_height_mm": 0},
    "living_dining_kitchen": _pending(),
    "living_dining":         _pending(),
    "dining_kitchen":        _pending(),
    "living_kitchen":        _pending(),
    # Rooms with no recognisable furniture are skipped by default.
    "unknown": {"floor_type": None, "floor_offset_mm": 0,
                "ceiling_type": None, "ceiling_height_mm": 0},
}

# Example of a filled rule (NOT real data, shows the format only):
# "wc": {"floor_type": "FA_FF_M40-TL10_Ceramic300x600_ChongTron", "floor_offset_mm": 0,
#        "ceiling_type": "AV_Ceiling_ThachCao_Chiu_Am", "ceiling_height_mm": 2600},

# ---------------------------------------------------------------------------
# 4. Company ceiling types to create if missing (R1: AV_ prefix)
#    Each is duplicated from BASE (must be a COMPOUND ceiling type; the template's
#    "Generic" is a Basic Ceiling with no layers, so it can't be used).
#    layers: top -> bottom. function: Structure, Substrate, Insulation, Finish1, Finish2, Membrane
#    material: an existing material name (e.g. "AV_Ceiling_600x1200"), or None.
# ---------------------------------------------------------------------------
CEILING_BASE_TYPE = "600 x 1200mm Grid"

CEILING_TYPES = [
    # Fill in, e.g. (NOT real data, format only):
    # {"name": "AV_Ceiling_ThachCao",
    #  "layers": [{"function": "Structure", "thickness_mm": 30, "material": None},
    #             {"function": "Finish2",   "thickness_mm": 9,  "material": "AV_Ceiling_600x1200"}]},
]
