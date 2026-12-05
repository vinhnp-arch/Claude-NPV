# -*- coding: utf-8 -*-
"""File status: READ-ONLY report of the open model (lib/av_file_status.py).
File & worksharing, what makes the file large or slow, warnings, links, project summary; each item graded
with advice. Opens pyRevit's output window and saves it as report.html (+ summary.json) in
revit-tools\\23_file-status\\NN_<model>_<date>\\. The report changes nothing.
v0.3: after the report it OFFERS a clean-up (purge unused + unused CAD line styles / patterns, AV_ items and
Autodesk defaults kept): checklist -> preview (rolled back) -> confirm -> one Ctrl+Z. Never saves or syncs."""
from pyrevit import revit, script, forms
from pyrevit import DB
from System import Int64

import av_file_status as FS

doc = revit.doc
output = script.get_output()
cfg = script.get_config("DanTrangHoanThien_config")
lang = "en"
try:
    lang = cfg.get_option("lang", "en") or "en"
except Exception:
    pass

TXT = {
    "en": {"title": u"File status", "ask": u"File status (read-only). Which scan?",
           "quick": u"Quick", "full": u"Full + geometry (slower)",
           "sizes": u"Full + family sizes in MB (about 1 min; opens ~40 families, the model is not changed)",
           "score": u"%d OK · %d to check · %d problems", "top": u"Top actions",
           "cols": [u"", u"Item", u"Found", u"Advice"], "none": u"Nothing urgent.",
           "saved": u"Report saved to: %s", "save_fail": u"Could not save the report: %s",
           "ro": u"Read-only: nothing in the model was changed.", "time": u"Scan time %.1f s (%s).",
           "progress": u"File status: %s",
           "c_title": u"Clean up (optional) - tick what to clean, then Preview",
           "c_purge": u"Purge unused items, repeated until nothing is left (%d now; AV_ items, legend types and Autodesk defaults kept)",
           "c_cad": u"Delete CAD leftovers nothing uses: IMPORT- line patterns / line styles (%d from CAD)",
           "c_btn": u"Preview", "c_no": u"Clean-up not offered: %s",
           "c_central": u"central file opened directly", "c_ro": u"the file is read-only",
           "c_prev": u"Clean-up preview (nothing changed yet)", "c_done": u"Clean-up done",
           "c_line": u"**%d items** to delete (+ %d removed with them) in %d purge pass(es) · %.1f s",
           "c_line_done": u"**%d items deleted** (+ %d removed with them) · %.1f s · one Ctrl+Z undoes it all",
           "c_kept": u"Kept: %d AV_ items, %d types shown in legends, %d Autodesk defaults (rule R3)%s",
           "c_safe": u"✅ Checked: none of the %d placed elements would be removed.",
           "c_lost": u"❌ WARNING: %d placed elements would also be removed: %s",
           "c_lost_confirm": u"\n\nWARNING: %d placed elements would also disappear (%s). Only continue if that is what you want.",
           "c_inuse": u", %d CAD line patterns / styles still in use",
           "c_failed": u"Could not delete %d (e.g. %s)",
           "c_cols": [u"Kind", u"Count"], "c_names": u"First names: %s",
           "c_confirm": u"Delete %d items now?\n\nAV_ items and Autodesk defaults are kept. One Ctrl+Z (Undo) brings everything back. The file is NOT saved: check the model, then save it yourself.%s",
           "c_unsaved": u"\n\nYou have unsaved changes: saving first gives you a clean way back.",
           "c_none": u"Nothing to clean.", "c_cancel": u"Clean-up cancelled: nothing changed.",
           "c_fail": u"Clean-up failed, everything rolled back: %s",
           "c_again": u"Run File status again to see the new numbers.",
           "c_note": u"Not checked for CAD line patterns: per-element overrides in views (such lines would show Solid)."},
    "vi": {"title": u"Tình trạng file", "ask": u"Tình trạng file (chỉ đọc). Quét kiểu nào?",
           "quick": u"Nhanh", "full": u"Đầy đủ + hình học (chậm hơn)",
           "sizes": u"Đầy đủ + dung lượng family (khoảng 1 phút; mở ~40 family, không thay đổi mô hình)",
           "score": u"%d đạt · %d cần xem · %d có vấn đề", "top": u"Việc nên làm trước",
           "cols": [u"", u"Mục", u"Hiện có", u"Lời khuyên"], "none": u"Không có gì gấp.",
           "saved": u"Đã lưu báo cáo: %s", "save_fail": u"Không lưu được báo cáo: %s",
           "ro": u"Chỉ đọc: không thay đổi gì trong mô hình.", "time": u"Thời gian quét %.1f s (%s).",
           "progress": u"Tình trạng file: %s",
           "c_title": u"Dọn dẹp (tùy chọn) - chọn mục cần dọn rồi bấm Xem trước",
           "c_purge": u"Purge mục không dùng, lặp đến khi hết (%d hiện tại; giữ mục AV_, type trong legend và mặc định Autodesk)",
           "c_cad": u"Xóa phần dư CAD không dùng: mẫu nét / kiểu nét IMPORT- (%d từ CAD)",
           "c_btn": u"Xem trước", "c_no": u"Không đề xuất dọn dẹp: %s",
           "c_central": u"đang mở trực tiếp file central", "c_ro": u"file chỉ đọc",
           "c_prev": u"Xem trước dọn dẹp (chưa thay đổi gì)", "c_done": u"Đã dọn dẹp",
           "c_line": u"**%d mục** sẽ xóa (+ %d mục đi kèm) qua %d lượt purge · %.1f s",
           "c_line_done": u"**Đã xóa %d mục** (+ %d mục đi kèm) · %.1f s · một lần Ctrl+Z hoàn tác tất cả",
           "c_kept": u"Giữ lại: %d mục AV_, %d type có trong legend, %d mặc định Autodesk (quy tắc R3)%s",
           "c_safe": u"✅ Đã kiểm tra: không phần tử nào trong %d phần tử đã đặt bị xóa.",
           "c_lost": u"❌ CẢNH BÁO: %d phần tử đã đặt cũng sẽ bị xóa: %s",
           "c_lost_confirm": u"\n\nCẢNH BÁO: %d phần tử đã đặt cũng sẽ mất (%s). Chỉ tiếp tục nếu bạn muốn vậy.",
           "c_inuse": u", %d mẫu nét / kiểu nét CAD vẫn đang dùng",
           "c_failed": u"Không xóa được %d (vd. %s)",
           "c_cols": [u"Loại", u"Số lượng"], "c_names": u"Một số tên: %s",
           "c_confirm": u"Xóa %d mục ngay?\n\nGiữ lại mục AV_ và mặc định Autodesk. Một lần Ctrl+Z (Undo) khôi phục tất cả. File KHÔNG được lưu: kiểm tra mô hình rồi tự lưu.%s",
           "c_unsaved": u"\n\nBạn đang có thay đổi chưa lưu: lưu trước để có đường quay lại an toàn.",
           "c_none": u"Không có gì để dọn.", "c_cancel": u"Đã hủy dọn dẹp: không thay đổi gì.",
           "c_fail": u"Dọn dẹp lỗi, đã hoàn tác tất cả: %s",
           "c_again": u"Chạy lại Tình trạng file để xem số liệu mới.",
           "c_note": u"Chưa kiểm tra với mẫu nét CAD: ghi đè đồ họa theo từng phần tử trong view (các nét đó sẽ thành nét liền)."},
}
X = TXT.get(lang, TXT["en"])
ICON = {"ok": u"✅", "warn": u"⚠️", "bad": u"❌", "info": u"ℹ️"}
ORDER = {"bad": 0, "warn": 1, "ok": 2, "info": 3}


def cell(s):
    return (s or u"").replace(u"|", u"/").replace(u"\n", u" ")


def links(ids):
    if not ids:
        return u""
    try:
        return u" " + output.linkify([DB.ElementId(Int64(i)) for i in ids[:10]])
    except Exception:
        return u""


def show(res):
    c = res["counts"]
    output.set_title(X["title"])
    output.print_md(u"# %s: %s" % (X["title"], doc.Title))
    output.print_md(u"**" + X["score"] % (c.get("ok", 0), c.get("warn", 0), c.get("bad", 0)) + u"**")
    output.print_md(u"## " + X["top"])
    if res["top"]:
        for i, r in enumerate(res["top"]):
            output.print_md(u"%d. %s **%s**: %s → %s" % (i + 1, ICON[r["status"]], cell(r["what"]),
                                                       cell(r["found"]), cell(r["advice"])))
    else:
        output.print_md(X["none"])
    for area in FS.AREAS:
        rows = [r for r in res["rows"] if r["area"] == area]
        if not rows:
            continue
        rows.sort(key=lambda r: ORDER.get(r["status"], 4))
        data = []
        for r in rows:
            data.append([ICON.get(r["status"], u""), cell(r["what"]), cell(r["found"]) + links(r["ids"]),
                         cell(r["advice"])])
        output.print_md(u"## " + FS.T(lang, area))
        output.print_table(table_data=data, columns=X["cols"])
    t = res["timings"]
    output.print_md(u"*" + X["time"] % (t.get("total", 0), u", ".join(
        u"%s %.1f" % (k, v) for k, v in sorted(t.items()) if k != "total")) + u"*")
    output.print_md(u"*%s*" % X["ro"])


def print_cleanup(c, title, done):
    s = FS.cleanup_summary(c)
    output.print_md(u"## " + title)
    if done:
        output.print_md(X["c_line_done"] % (len(c["deleted"]), c["also"], c["s"]))
    else:
        output.print_md(X["c_line"] % (len(c["deleted"]), c["also"], c["passes"], c["s"]))
    if s["deleted"]:
        output.print_table(table_data=[[cell(k), n] for k, n in s["deleted"]], columns=X["c_cols"])
        output.print_md(X["c_names"] % cell(u", ".join(d["name"] for d in c["deleted"][:25])))
    output.print_md(X["c_kept"] % (s["kept_av"], s["kept_legend"], s["kept_default"],
                                   X["c_inuse"] % c["cad_in_use"] if c["cad_in_use"] else u""))
    if c["lost_placed"]:
        output.print_md(X["c_lost"] % (len(c["lost_placed"]), cell(u", ".join(u"%s %d" % kv for kv in s["lost"]))))
    else:
        output.print_md(X["c_safe"] % c.get("placed_checked", 0))
    if c["failed"]:
        output.print_md(X["c_failed"] % (len(c["failed"]), cell(u"; ".join(
            u"%s (%s)" % (f["name"], f["why"][:60]) for f in c["failed"][:3]))))


def offer_cleanup(res):
    """Checklist -> preview (rolled back) -> confirm -> clean-up as one undo step. Never saves."""
    summ = res["summary"]
    if doc.IsReadOnly:
        output.print_md(X["c_no"] % X["c_ro"])
        return
    for r in res["rows"]:
        if r["area"] == "file" and r["status"] == "bad" and r["found"] == FS.T(lang, "m_central"):
            output.print_md(X["c_no"] % X["c_central"])
            return
    n_purge = summ.get("purgeable", 0)
    n_cad = summ.get("import_patterns", 0)
    opts = []
    if n_purge:
        opts.append(X["c_purge"] % n_purge)
    if n_cad:
        opts.append(X["c_cad"] % n_cad)
    if not opts:
        return
    picked = forms.SelectFromList.show(opts, multiselect=True, title=X["c_title"], button_name=X["c_btn"])
    if not picked:
        return
    actions = set()
    for p in picked:
        if n_purge and p == X["c_purge"] % n_purge:
            actions.add("purge")
        else:
            actions.add("cad")
    with forms.ProgressBar(title=X["progress"] % X["c_btn"]) as pb:
        def prog(k, n, name):
            pb.title = X["progress"] % name
            pb.update_progress(k, n)
        prev = FS.cleanup(doc, actions, commit=False, progress=prog)
    print_cleanup(prev, X["c_prev"], False)
    if "cad" in actions:
        output.print_md(u"*%s*" % X["c_note"])
    if not prev["deleted"]:
        output.print_md(X["c_none"])
        return
    msg = X["c_confirm"] % (len(prev["deleted"]), X["c_unsaved"] if doc.IsModified else u"")
    if prev["lost_placed"]:
        ps = FS.cleanup_summary(prev)
        msg += X["c_lost_confirm"] % (len(prev["lost_placed"]), u", ".join(u"%s %d" % kv for kv in ps["lost"][:5]))
    if not forms.alert(msg, title=X["title"], yes=True, no=True):
        output.print_md(X["c_cancel"])
        return
    with forms.ProgressBar(title=X["progress"] % X["c_done"]) as pb:
        def prog2(k, n, name):
            pb.title = X["progress"] % name
            pb.update_progress(k, n)
        done = FS.cleanup(doc, actions, commit=True, progress=prog2)
    print_cleanup(done, X["c_done"], True)
    output.print_md(u"*%s*" % X["c_again"])


pick = forms.CommandSwitchWindow.show([X["quick"], X["full"], X["sizes"]], message=X["ask"])
if pick:
    deep = (pick == X["full"])
    sizes = (pick == X["sizes"])
    with forms.ProgressBar(title=X["progress"] % u"…") as pb:
        def prog(k, n, name):
            pb.title = X["progress"] % name
            pb.update_progress(k, n)
        res = FS.run(doc, lang, deep=deep, progress=prog, sizes=sizes, uiapp=__revit__)  # noqa: F821
    show(res)
    try:
        offer_cleanup(res)
    except Exception as ex:
        output.print_md(X["c_fail"] % ex)
    try:
        folder = FS.next_folder(FS.out_root(), doc.Title)
        output.print_md(X["saved"] % folder)
        FS.save_summary(folder, res)
        output.save_contents(folder + u"\\report.html")
    except Exception as ex:
        output.print_md(X["save_fail"] % ex)
