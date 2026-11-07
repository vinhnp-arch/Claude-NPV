# -*- coding: utf-8 -*-
"""
Company naming rules for the tools ("Follow ISO settings" switch).
=================================================================
MIRRORS `revit-tools/references/02_naming.md` (2026-10-29). When the user updates that file,
update this one in the same change (the button folder is shared without the skills folder,
so the tools can't read the .md at run time). Gaps stay empty here, never guessed.

Python 2/3 (the buttons run IronPython 2.7). Read-only helpers; nothing changes the model.
"""
import re

# N2: drawing-set prefix -> stage. N6: drawing set (Lọc Giai Đoạn Hồ Sơ) per prefix ("" = not known yet)
STAGES = [
    # (prefix, stage name, Lọc Giai Đoạn Hồ Sơ, prefix of its view templates)
    ("AC", u"PAKT", u"", u""),                                   # [Chờ bổ sung]
    ("AS", u"TKCS", u"", u""),                                   # [Chờ bổ sung]
    ("AF", u"Thẩm tra PCCC TKCS", u"01_HoSoThietKeCoSo", u"AF"),  # AF sheets: set from AFF (Cần xác nhận lại)
    ("AFF", u"Thẩm duyệt PCCC", u"01_HoSoThietKeCoSo", u"AF"),
    ("ACD", u"TKBVTC", u"02_HoSoThietKeBanVeThiCong", u"ACD"),
]

# N6a / N6b: folders (Lọc Thư Mục Sheet) per prefix. AC / AS: [Chờ bổ sung]
_ACD = [u"00. PhanChung", u"01. MatBang", u"02. MatDung", u"03. MatCat", u"04. ChiTietThangMay",
        u"05. ChiTietThangBo", u"06. ChiTietDuongDoc", u"07. ChiTietCua", u"08. MatBangTuongXay",
        u"09. MatBangHoanThienSan", u"10. MatBangHoanThienTran", u"11. ChiTietCanHo",
        u"12. ChiTietVeSinhChung", u"13. ChiTietBeBoiLocker", u"14. ChiTietLanCanLouver",
        u"15. ChiTietTamCapDuongDoc", u"16. ChiTietMaiSanh", u"17. ChiTietPhongKyThuat",
        u"18. ChiTietChongChayLan", u"19. ChiTietChongTham", u"20. ChiTietChongMoi",
        u"21. ChiTietSonKeVach", u"22. ChiTietSanVuonCanhQuan", u"23. ChiTietKhac"]
_PCCC = [u"00. PhanChung", u"01. MatBang", u"02. MatDung", u"03. MatCat", u"04. ChiTietThangMay",
         u"05. ChiTietThangBo", u"06. ChiTietDuongDoc", u"07. ChiTietCua", u"08. ChiTietKhac"]
FOLDERS = {"ACD": _ACD, "AF": _PCCC, "AFF": _PCCC, "AC": [], "AS": []}

# older spellings accepted when reading (02_naming N6a), the correct one is written
OLD_SPELLING = {u"11. ChiTietCanhHo": u"11. ChiTietCanHo", u"17. ChiTietpPhongKyThuat": u"17. ChiTietPhongKyThuat"}

# Folder suggestion from words in the callout's name (user 2026-10-29: suggest if cheap, always allow
# choosing). Keywords are a guess: Cần xác nhận lại. First match wins; checked without accents too.
SUGGEST = [
    ([u"THANG MÁY", u"SẢNH THANG", u"THANG MAY", u"SANH THANG"], u"04"),
    ([u"THANG BỘ", u"THANG BO"], u"05"),
    ([u"CĂN HỘ", u"CAN HO"], u"11"),
    ([u"VỆ SINH", u"WC", u"VE SINH"], u"12"),
]


def stage(prefix):
    for s in STAGES:
        if s[0] == prefix:
            return s
    return None


def stage_usable(prefix):
    """A stage can be used only when its folders and drawing set are known."""
    s = stage(prefix)
    return bool(s and s[2] and FOLDERS.get(prefix))


def folder_code(folder):
    m = re.match(r"^\s*(\d+)\.", folder or u"")
    return m.group(1) if m else u""


def suggest_folder(prefix, name):
    """Folder of `prefix` suggested from the callout name, or u''."""
    up = (name or u"").upper()
    for words, code in SUGGEST:
        for w in words:
            if w in up:
                for f in FOLDERS.get(prefix) or []:
                    if folder_code(f) == code:
                        return f
    return u""


def next_sheet_number(existing, prefix, folder):
    """`<prefix>.<NN>.<next free>`: 2 digits counting from 00 (02_naming N3), 3 digits past 99."""
    code = folder_code(folder)
    if not code:
        return u""
    pat = re.compile(r"^%s\.%s\.(\d+)$" % (re.escape(prefix), re.escape(code)))
    used = set()
    for n in existing:
        m = pat.match(n or u"")
        if m:
            used.add(int(m.group(1)))
    k = 0
    while k in used:
        k += 1
    return u"%s.%s.%s" % (prefix, code, (u"%02d" % k) if k < 100 else (u"%03d" % k))


def template_matches(tname, prefix, folder):
    """View template of that stage + folder: 'ACD.04_…', 'ACD.11.3_…' (also 'ACD.16.1 …', seen in the template)."""
    s = stage(prefix)
    tp = s[3] if s else u""
    code = folder_code(folder)
    if not tp or not code:
        return False
    return re.match(r"^%s\.%s([._ ]|$)" % (re.escape(tp), re.escape(code)), tname or u"") is not None


def name_warnings(name):
    """Warnings only (never blocking): not in capitals, no accents, 'Copy'."""
    out = []
    n = name or u""
    if not n:
        return out
    letters = [ch for ch in n if ch.isalpha()]
    if letters and n != n.upper():
        out.append("caps")
    plain = True                    # plain loop: all(<generator>) fails in IronPython
    for ch in letters:
        if ord(ch) >= 128:
            plain = False
    if letters and plain and re.search(u"[A-Za-z]{3,}", n):
        out.append("accents")
    if re.search(r"\bcopy\s*\d*\b", n, re.I):
        out.append("copy")
    return out
