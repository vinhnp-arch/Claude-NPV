# -*- coding: utf-8 -*-
"""Setup check: READ-ONLY report of what the dàn trang tools need in this model (lib/av_setup_check.py).
Opens pyRevit's output window; changes nothing."""
from pyrevit import revit, script

import av_setup_check as SC

doc = revit.doc
output = script.get_output()
cfg = script.get_config("DanTrangHoanThien_config")
lang = "en"
try:
    lang = cfg.get_option("lang", "en") or "en"
except Exception:
    pass

HEAD = {"en": (u"Setup check", u"%d OK · %d to check · %d missing",
               [u"", u"Where", u"What", u"Found", u"How to fix"], u"Read-only: nothing was changed."),
        "vi": (u"Kiểm tra thiết lập", u"%d đạt · %d cần xem · %d thiếu",
               [u"", u"Ở đâu", u"Mục", u"Hiện có", u"Cách sửa"], u"Chỉ đọc: không thay đổi gì.")}
ICON = {"ok": u"✅", "warn": u"⚠️", "bad": u"❌"}
ORDER = {"bad": 0, "warn": 1, "ok": 2}

res = SC.run(doc, lang)
h = HEAD.get(lang, HEAD["en"])
c = res["counts"]
output.print_md(u"## %s: %s" % (h[0], doc.Title))
output.print_md(u"**" + h[1] % (c.get("ok", 0), c.get("warn", 0), c.get("bad", 0)) + u"**")
rows = sorted(res["rows"], key=lambda r: ORDER.get(r["status"], 3))
data = []
for r in rows:
    data.append([ICON.get(r["status"], u""), r["area"], r["what"], r["detail"], r["fix"]])
output.print_table(table_data=data, columns=h[2])
output.print_md(u"*%s*" % h[3])
