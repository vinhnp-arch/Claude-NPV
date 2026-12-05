# -*- coding: utf-8 -*-
"""Agent wrapper: the CHI TIẾT CHUNG THANG MÁY sheet (av_chi_tiet_thang_may.make_sheet).
MODIFIES THE MODEL: one new sheet + viewports (dry run first). Engine: CPython.
Inputs:
  bands: [{"label": "TM", "views": {"elev": id, "plan": id, "side": id, "d_side": id, ...}}, ...] top to bottom
  titleblock: "Family : Type" (default: first title block whose name has 'A1')
  number, name: sheet number / name (placeholders: Cần xác nhận lại against 02_naming.md)
  sheet_params: {"Lọc Giai Đoạn Hồ Sơ": ..., "Lọc Thư Mục Sheet": ...} (default: copied from a lift sheet of the model)
"""
import sys
import time

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)
import av_chi_tiet_thang_may as ctm
import av_dan_trang as adt
try:
    import importlib
    importlib.reload(ctm)
except Exception:
    pass
from pyrevit.api import DB

inp = inputs if "inputs" in dir() else {}  # noqa: F821
t0 = time.time()
out = {"errors": []}
tb = None
want = inp.get("titleblock")
for s in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_TitleBlocks).WhereElementIsElementType():
    nm = s.FamilyName + " : " + s.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString()
    if (want and nm == want) or (not want and tb is None and "A1" in nm):
        tb = s
area = adt.titleblock_area(doc, tb)          # outside a transaction (opens the family in memory)
out["titleblock"] = tb.FamilyName
out["area_mm"] = [round(v, 1) for v in area] if area else None
if area is None:
    out["errors"].append("drawing area not found in the title block")
else:
    t = DB.Transaction(doc, "AV TM sheet")
    t.Start()
    try:
        bands = []
        for b in inp.get("bands", []):
            bands.append([(k, doc.GetElement(DB.ElementId(int(i)))) for k, i in b["views"].items()])
        sh, rep = ctm.make_sheet(doc, bands, tb.Id, area, inp.get("number", "AV-TM.01"),
                                 inp.get("name", u"CHI TIẾT CHUNG THANG MÁY"))
        # browser filters (e.g. KienTruc_TKBVTC) hide sheets with empty 'Lọc ...' values: fill them from the
        # input, else copy them from an existing lift sheet of the model (never invented)
        params = inp.get("sheet_params")
        if not params:
            params = {}
            for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
                a = s.LookupParameter(u"Lọc Giai Đoạn Hồ Sơ")
                if s.Id != sh.Id and u"THANG MÁY" in s.Name.upper() and a and a.AsString():
                    for n in (u"Lọc Giai Đoạn Hồ Sơ", u"Lọc Thư Mục Sheet"):
                        p = s.LookupParameter(n)
                        if p and p.AsString():
                            params[n] = p.AsString()
                    break
        for n, val in params.items():
            p = sh.LookupParameter(n)
            if p and not p.IsReadOnly:
                p.Set(val)
        out["sheet_params"] = params
        if not params:
            out["errors"].append("sheet folder parameters left empty: the browser may hide the sheet")
        out.update(rep)
        out["sheet"] = ctm._iv(sh.Id)
        t.Commit()
    except Exception:
        import traceback
        t.RollBack()
        out["errors"].append(traceback.format_exc())
out["seconds"] = round(time.time() - t0, 1)
result = out
