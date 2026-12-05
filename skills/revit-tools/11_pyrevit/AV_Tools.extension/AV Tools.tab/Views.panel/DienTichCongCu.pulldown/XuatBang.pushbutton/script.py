# -*- coding: utf-8 -*-
"""Xuat bang: area table of the tool's scheme -> CSV for Excel (read only)."""
import io
import os

from pyrevit import revit, forms, script
from pyrevit.api import DB
import System

import av_dien_tich_can_ho as core
import av_dien_tich_hoan_thien as ht
import av_dien_tich_cmd as cmd

doc = revit.doc
L = cmd.lang()
TITLE = cmd.m(L, "title") + u" · " + (u"Xuất bảng" if L == "vi" else u"Export")
T = {
    "none": (u"No Area in scheme '%s' yet: run Diện tích căn hộ first.",
             u"Chưa có Area nào trong scheme '%s': chạy Diện tích căn hộ trước."),
    "level": (u"This level only (%s)", u"Chỉ tầng đang mở (%s)"),
    "all": (u"Whole project (%d apartments)", u"Cả dự án (%d căn)"),
    "empty": (u"This level has no apartment in the table.", u"Tầng này chưa có căn nào trong bảng."),
    "saved": (u"Saved %d apartments to:\n%s\n\nOpen it?", u"Đã lưu %d căn vào:\n%s\n\nMở file?"),
    "head": (u"AREA TABLE", u"BẢNG THỐNG KÊ DIỆN TÍCH"),
    "cols": ([u"STT", u"LEVEL", u"CODE", u"NAME", u"AREA (m²)"], [u"STT", u"TẦNG", u"MÃ CĂN", u"TÊN", u"DIỆN TÍCH (m²)"]),
    "total": (u"TOTAL", u"TỔNG CỘNG"),
}


def t(key, *args):
    s = T[key][1 if L == "vi" else 0]
    return s % args if args else s


scheme = None
for s in DB.FilteredElementCollector(doc).OfClass(DB.AreaScheme):
    if s.Name == core.DEFAULTS["scheme"]:
        scheme = s
if scheme is None:
    forms.alert(t("none", core.DEFAULTS["scheme"]), title=TITLE, exitscript=True)
every = ht.table_rows(doc, scheme.Id)
if not every:
    forms.alert(t("none", core.DEFAULTS["scheme"]), title=TITLE, exitscript=True)

v = doc.ActiveView
choices = [t("all", len(every))]
lvl = None
try:
    if isinstance(v, DB.ViewPlan) and v.GenLevel is not None:
        lvl = v.GenLevel
        choices.insert(0, t("level", lvl.Name))
except Exception:
    lvl = None
ch = forms.CommandSwitchWindow.show(choices, message=TITLE)
if not ch:
    script.exit()
one = lvl is not None and ch == choices[0] and len(choices) == 2
rows = ht.table_rows(doc, scheme.Id, lvl.Id if one else None)
if not rows:
    forms.alert(t("empty"), title=TITLE, exitscript=True)

default = u"AV_DienTich_%s_%s" % (doc.Title, lvl.Name if one else u"ca-du-an")
path = forms.save_file(file_ext="csv", default_name=default)
if not path:
    script.exit()

# Excel reads CSV with the Windows list separator and decimal sign
cult = System.Globalization.CultureInfo.CurrentCulture
sep = cult.TextInfo.ListSeparator or u","
dp = cult.NumberFormat.NumberDecimalSeparator or u"."


def num(x):
    return (u"%.2f" % x).replace(u".", dp)


def cell(s):
    s = u"%s" % s
    if sep in s or u'"' in s or u"\n" in s:
        s = u'"' + s.replace(u'"', u'""') + u'"'
    return s


tot = 0.0
lines = [cell(t("head")), sep.join([cell(c) for c in t("cols")])]
for stt, lv, code, name, m2 in rows:
    tot += m2
    lines.append(sep.join([cell(stt), cell(lv), cell(code), cell(name), num(m2)]))
lines.append(sep.join([cell(t("total")), u"", u"", u"", num(tot)]))
with io.open(path, "w", encoding="utf-8-sig", newline=u"\r\n") as f:
    f.write(u"\n".join(lines))

out = script.get_output()
out.print_md(u"## %s (%d)" % (t("head"), len(rows)))
table = []
for r in rows:
    table.append([r[0], r[1], r[2], r[3], u"%.2f" % r[4]])
table.append([u"", u"", u"**%s**" % t("total"), u"", u"**%.2f**" % tot])
out.print_table(table, columns=t("cols"))
out.print_md(u"`%s`" % path)
if forms.alert(t("saved", len(rows), path), title=TITLE, yes=True, no=True):
    os.startfile(path)
