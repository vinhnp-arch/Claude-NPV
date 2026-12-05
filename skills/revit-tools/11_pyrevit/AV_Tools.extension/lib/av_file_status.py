# -*- coding: utf-8 -*-
"""File status (v0.1, 2026-11-17, user: "a tool for revit that reports the current file status ... maybe check
what's making the file lag or too large"; user choices: one NPV_Tool button, screen + saved HTML, graded with
advice, no change to the model).

The REPORT is read-only. Only cleanup(..., commit=True) changes the model (v0.3), and only when the user
confirms it in the button; it never saves or syncs.

v0.2 (2026-11-17, user: "should also report the size of large object"; user choice: exact MB for the most
likely heavy families): sizes=True opens each candidate family (EditFamily, never one the user has open in the
Family Editor), saves a copy over ONE temp file %TEMP%\\NPV_FileStatus\\measure.rfa, reads its size and what is
inside (CAD imports, images, nested families, types), closes it without saving. The project is not changed.
Images get an uncompressed-size estimate, imported CAD a count of drawn objects (deep / sizes only).

v0.3 (2026-11-17, user: "can the tool offer to clean up automatically?"; user choices: purge unused + CAD
leftovers only; keep AV_ items and Autodesk defaults; checklist + preview): cleanup(doc, actions, commit)
actions "purge" (Revit's unused list, repeated until nothing is left, minus kept items) and "cad" (IMPORT-
line styles no line uses, IMPORT- line patterns nothing uses). commit=False = preview (everything rolled back);
commit=True = one TransactionGroup, one Ctrl+Z. Never saves.

run(doc, lang="en", deep=False, disk=True, progress=None, sizes=False) ->
    {"version", "rows": [{"status": ok|warn|bad|info, "area", "what", "found", "advice", "ids", "weight"}],
     "counts": {"ok", "warn", "bad"}, "top": [row, ...], "summary": {numbers}, "timings": {check: s}}

Areas (sections, in this order): file, lag, health, links, project.
`deep` adds the geometry weight of the heaviest families (slower). `disk` = False skips reading the .rvt
file on disk (file size, saved-in version, last saved time).
Grading limits are in LIMITS (assumptions, "Cần xác nhận lại": no office standard gives them).
IronPython 2.7 (button) and CPython (agent) both: no f-strings.
"""
import os
import time
import datetime
import tempfile

try:
    from pyrevit.api import DB
except Exception:
    from pyrevit import DB

from System.Collections.Generic import HashSet

VERSION = "0.3"
SIZE_CANDIDATES = 40                  # families measured in the 'family sizes' scan

# Grading limits: (check, problem). Assumptions, change here. Sizes in MB, ratios in %.
LIMITS = {
    "file_mb": (300, 600),
    "warnings": (500, 2000),
    "imported_cad": (1, 10),          # >= 1 check, >= 10 problem
    "cad_3d": (1, 5),                 # CAD links / imports visible in all views (not "current view only")
    "inplace": (20, 50),
    "purgeable": (200, 1000),
    "views_off_pct": (30, 50),
    "image_px": (4000, 8000),         # longest side of a raster image
    "copy_views": (20, 100),          # views named "Copy" / "Copy of"
    "import_patterns": (10, 50),      # line / fill patterns and line styles brought in from CAD
    "group_members": (500, 2000),     # members x instances of one group type
    "rooms_bad": (1, 20),             # unplaced + not enclosed rooms
    "family_mb": (5, 15),             # saved .rfa size of one family
    "image_mb": (20, 60),             # uncompressed estimate of one raster image (w x h x 4 bytes)
    "cad_objects": (5000, 20000),     # drawn objects in one imported CAD
}

AREAS = ("file", "lag", "health", "links", "project")

# ---------------------------------------------------------------- texts (EN, VI)
TX = {
    # sections
    "file": (u"File & worksharing", u"File & làm việc nhóm"),
    "lag": (u"Size & lag causes", u"Nguyên nhân nặng / chậm"),
    "health": (u"Model health", u"Sức khỏe mô hình"),
    "links": (u"Links", u"Liên kết"),
    "project": (u"Project summary", u"Tóm tắt dự án"),
    # file
    "f_path": (u"File path", u"Đường dẫn file"),
    "f_cloud": (u"Cloud model", u"Mô hình cloud"),
    "f_unsaved": (u"Never saved (new file)", u"Chưa lưu lần nào (file mới)"),
    "f_size": (u"File size on disk", u"Dung lượng file"),
    "f_size_adv": (u"Large file: purge unused, remove imported CAD / images, check the heavy families below. "
                   u"Compact on the next save (Save As → Options → Compact).",
                   u"File lớn: purge mục không dùng, bỏ CAD / ảnh import, xem các family nặng bên dưới. "
                   u"Nén file khi lưu (Save As → Options → Compact)."),
    "f_ver": (u"Saved in Revit version", u"Lưu bằng phiên bản Revit"),
    "f_ver_old": (u"%s on disk, running %s", u"%s trên đĩa, đang chạy %s"),
    "f_ver_adv": (u"Every open upgrades the file again (slow). Agree with the team, then save it once in this version.",
                  u"Mỗi lần mở Revit lại nâng cấp file (chậm). Thống nhất với nhóm rồi lưu lại một lần bằng phiên bản này."),
    "f_mode": (u"File type", u"Loại file"),
    "m_plain": (u"Not workshared", u"Không làm việc nhóm"),
    "m_detached": (u"Detached copy", u"Bản sao detached"),
    "m_central": (u"CENTRAL file opened directly", u"Đang mở trực tiếp file CENTRAL"),
    "m_local": (u"Local copy of %s", u"Bản local của %s"),
    "m_central_adv": (u"Close it and open a local copy (or a detached copy) instead.",
                      u"Đóng lại và mở bản local (hoặc bản detached)."),
    "f_mod": (u"Unsaved changes", u"Thay đổi chưa lưu"),
    "f_mod_yes": (u"yes", u"có"),
    "f_mod_no": (u"no", u"không"),
    "f_mod_adv": (u"Save (or sync) soon.", u"Lưu (hoặc sync) sớm."),
    "f_time": (u"Last saved on this PC", u"Lưu lần cuối trên máy này"),
    "f_start": (u"Starting view", u"View khởi động"),
    "f_start_none": (u"not set (opens the last view)", u"chưa đặt (mở view cuối cùng)"),
    "f_start_adv": (u"Set a light starting view (a drafting view or a cover sheet): Manage → Starting View. Opens faster.",
                    u"Đặt view khởi động nhẹ (drafting view hoặc sheet bìa): Manage → Starting View. Mở file nhanh hơn."),
    "f_ws": (u"Workset \"%s\"", u"Workset \"%s\""),
    "f_ws_found": (u"%s · %d elements · owner: %s", u"%s · %d phần tử · người giữ: %s"),
    "ws_open": (u"open", u"mở"),
    "ws_closed": (u"closed", u"đóng"),
    "ws_edit": (u"editable", u"đang giữ"),
    "f_ws_link": (u"Links on their own worksets", u"Liên kết nằm trên workset riêng"),
    "f_ws_link_bad": (u"%d link(s) share a workset with model elements: %s",
                      u"%d liên kết chung workset với phần tử mô hình: %s"),
    "f_ws_link_adv": (u"Put each link (or all links) on its own workset, so it can be closed when opening the file.",
                      u"Đặt liên kết lên workset riêng để có thể đóng khi mở file."),
    # lag
    "l_cad": (u"Imported CAD (not linked)", u"CAD import (không link)"),
    "l_cad_adv": (u"Imports copy every DWG layer, line style and pattern into the model. Link the DWGs instead; "
                  u"delete imports in views that are not on sheets.",
                  u"CAD import chép mọi layer, kiểu nét, mẫu tô vào mô hình. Hãy link DWG thay vì import; "
                  u"xóa CAD import trong các view không có trên sheet."),
    "l_cad3d": (u"CAD visible in all views (not 'current view only')", u"CAD hiện ở mọi view (không 'current view only')"),
    "l_cad3d_adv": (u"Re-link these with 'Current view only' so they don't load in 3D and every plan.",
                    u"Link lại với 'Current view only' để CAD không tải trong 3D và mọi mặt bằng."),
    "l_img": (u"Raster images", u"Ảnh raster"),
    "l_img_found": (u"%d image(s), %d placed · largest %s (%d × %d px)", u"%d ảnh, %d đã đặt · lớn nhất %s (%d × %d px)"),
    "l_img_adv": (u"Resize big images to what the sheet needs (about 150–200 dpi) and reload; delete unused ones.",
                  u"Giảm kích thước ảnh lớn theo nhu cầu bản vẽ (khoảng 150–200 dpi) rồi nạp lại; xóa ảnh không dùng."),
    "l_purge": (u"Purgeable (unused) items", u"Mục không dùng (purge được)"),
    "l_purge_adv": (u"Use the clean-up offered after this report (keeps AV_ items, legend types and Autodesk defaults), "
                    u"rather than Manage → Purge Unused, which would remove those too.",
                    u"Dùng phần dọn dẹp đề xuất sau báo cáo này (giữ mục AV_, type trong legend, mặc định Autodesk), "
                    u"thay vì Manage → Purge Unused (sẽ xóa cả những mục đó)."),
    "l_purge_kept": (u" · + %d kept on purpose (AV_, legends, Autodesk defaults)",
                     u" · + %d giữ lại có chủ đích (AV_, legend, mặc định Autodesk)"),
    "l_purge_na":(u"not available in this Revit version", u"không có trong phiên bản Revit này"),
    "l_inplace": (u"In-place families", u"Family in-place"),
    "l_inplace_adv": (u"In-place families are heavy and copy their geometry per instance. Turn repeated ones into loadable families.",
                      u"Family in-place nặng và chép hình học cho từng bản. Chuyển các cái lặp lại thành family nạp được."),
    "l_fam": (u"Families / types", u"Family / type"),
    "l_fam_found": (u"%d families · %d types · %d family instances", u"%d family · %d type · %d bản đặt"),
    "l_top_fam": (u"Most placed families", u"Family đặt nhiều nhất"),
    "l_groups": (u"Groups", u"Group"),
    "l_groups_found": (u"%d group types (%d unused) · %d groups placed", u"%d loại group (%d không dùng) · %d group đã đặt"),
    "l_biggroup": (u"Largest group types (members × copies)", u"Loại group lớn nhất (phần tử × số bản)"),
    "l_biggroup_adv": (u"Big or many-copy groups slow every edit. Split them, or use a link / assembly for repeated units.",
                       u"Group lớn / nhiều bản làm chậm mọi chỉnh sửa. Tách nhỏ, hoặc dùng link / assembly cho cụm lặp lại."),
    "l_dopt": (u"Design options", u"Design option"),
    "l_dopt_adv": (u"Delete or accept old design options you no longer need.",
                   u"Xóa hoặc chấp nhận các design option cũ không còn dùng."),
    "l_elems": (u"Elements by category (top 15)", u"Phần tử theo nhóm (15 nhóm lớn nhất)"),
    "l_pat": (u"Patterns / line styles from CAD", u"Mẫu nét / mẫu tô / kiểu nét từ CAD"),
    "l_pat_found": (u"%d line patterns · %d fill patterns · %d line styles", u"%d mẫu nét · %d mẫu tô · %d kiểu nét"),
    "l_pat_adv": (u"Leftovers from CAD imports. Purge them (Purge Unused), or remove line styles in Manage → Additional Settings → Line Styles.",
                  u"Phần dư từ CAD import. Purge (Purge Unused), hoặc xóa kiểu nét ở Manage → Additional Settings → Line Styles."),
    "l_views": (u"Views not on sheets", u"View không có trên sheet"),
    "l_views_found": (u"%d of %d views (%d %%)", u"%d / %d view (%d %%)"),
    "l_views_adv": (u"Delete working views you no longer need (keep a 'Working' folder small).",
                    u"Xóa các view làm việc không còn dùng (giữ thư mục 'Working' gọn)."),
    "l_copy": (u"Views named 'Copy'", u"View tên có 'Copy'"),
    "l_copy_adv": (u"Probably forgotten duplicates: rename the ones you keep, delete the rest.",
                   u"Có thể là bản sao bị quên: đổi tên cái cần giữ, xóa phần còn lại."),
    "l_notpl": (u"Views without a view template", u"View không có view template"),
    "l_geo": (u"Heaviest families (geometry faces × copies)", u"Family nặng nhất (số mặt hình học × số bản)"),
    "l_geo_found": (u"%s faces × %d = %s", u"%s mặt × %d = %s"),
    "l_geo_adv": (u"Simplify these families (coarse / medium detail levels, fewer voids and sweeps) or swap for lighter ones.",
                  u"Đơn giản hóa các family này (mức coarse / medium, ít void và sweep) hoặc thay bằng family nhẹ hơn."),
    "l_geo_skip": (u"Not run (choose 'Full + geometry' for it)", u"Chưa chạy (chọn 'Đầy đủ + hình học')"),
    "l_imgsize": (u"Largest images (size uncompressed, estimate)", u"Ảnh lớn nhất (dung lượng chưa nén, ước tính)"),
    "l_cadsize": (u"Imported CAD size: %s", u"Dung lượng CAD import: %s"),
    "l_cadsize_found": (u"%s drawn objects · in %s", u"%s đối tượng · trong %s"),
    "l_fsize_sum": (u"Family sizes (measured)", u"Dung lượng family (đo thật)"),
    "l_fsize_sum_found": (u"%d families measured · %.1f MB together (about %d %% of the file) · %d skipped",
                          u"Đã đo %d family · tổng %.1f MB (khoảng %d %% dung lượng file) · bỏ qua %d"),
    "l_fsize_sum_nofile": (u"%d families measured · %.1f MB together · %d skipped",
                           u"Đã đo %d family · tổng %.1f MB · bỏ qua %d"),
    "l_fsize": (u"Family size: %s", u"Dung lượng family: %s"),
    "l_fsize_found": (u"%.2f MB · %s · %d types · %d placed%s", u"%.2f MB · %s · %d type · %d bản đặt%s"),
    "l_fsize_inside": (u" · inside: %s", u" · bên trong: %s"),
    "in_cad": (u"%d CAD import(s)", u"%d CAD import"),
    "in_img": (u"%d image(s)", u"%d ảnh"),
    "in_nest": (u"%d nested families", u"%d family lồng"),
    "adv_cad": (u"remove the CAD imported inside the family (redraw with lines)",
                u"bỏ CAD import trong family (vẽ lại bằng nét)"),
    "adv_img": (u"shrink or remove its images", u"giảm / bỏ ảnh bên trong"),
    "adv_types": (u"cut unused types (or use a type catalog)", u"bỏ type không dùng (hoặc dùng type catalog)"),
    "adv_nest": (u"check the nested families (purge them inside the family)", u"kiểm tra family lồng (purge bên trong family)"),
    "adv_geo": (u"simplify the geometry (fewer voids / sweeps, coarse / medium versions)",
                u"đơn giản hóa hình học (ít void / sweep, bản coarse / medium)"),
    "adv_fam": (u"Open it in the Family Editor: %s; purge it, then reload it.",
                u"Mở trong Family Editor: %s; purge rồi nạp lại."),
    "fs_nomb": (u"size not measured", u"chưa đo dung lượng"),
    "fs_skip_err": (u"could not be opened: %s", u"không mở được: %s"),
    "fs_skip_open":(u"open in your Family Editor (not touched)", u"đang mở trong Family Editor của bạn (không đụng tới)"),
    "fs_none": (u"Not run (choose 'Full + family sizes' for it)", u"Chưa chạy (chọn 'Đầy đủ + dung lượng family')"),
    # health
    "h_warn":(u"Warnings", u"Cảnh báo (warnings)"),
    "h_warn_adv": (u"Fix the biggest groups first (below). Overlapping walls, duplicate instances and room separation lines are usually quick.",
                   u"Sửa các nhóm lớn nhất trước (bên dưới). Tường chồng, bản đặt trùng và đường phân phòng thường sửa nhanh."),
    "h_warn_type": (u"× %d", u"× %d"),
    "h_rooms": (u"Rooms", u"Phòng"),
    "h_rooms_found": (u"%d placed · %d not placed · %d not enclosed / redundant",
                      u"%d đã đặt · %d chưa đặt · %d không kín / trùng"),
    "h_rooms_adv": (u"Delete unplaced rooms you don't need; fix boundaries of not-enclosed / redundant rooms.",
                    u"Xóa phòng chưa đặt không dùng; sửa ranh giới phòng không kín / trùng."),
    # links
    "k_rvt": (u"Revit link", u"Link Revit"),
    "k_ifc": (u"IFC link", u"Link IFC"),
    "k_cad": (u"CAD link", u"Link CAD"),
    "k_img": (u"Image / PDF link", u"Link ảnh / PDF"),
    "k_none": (u"No links", u"Không có liên kết"),
    "k_found": (u"%s · %s · %d placed%s · %s", u"%s · %s · %d bản đặt%s · %s"),
    "k_loaded": (u"loaded", u"đã tải"),
    "k_unloaded": (u"NOT LOADED", u"CHƯA TẢI"),
    "k_notfound": (u"FILE NOT FOUND", u"KHÔNG TÌM THẤY FILE"),
    "k_overlay": (u"overlay", u"overlay"),
    "k_attach": (u"attachment", u"attachment"),
    "k_nested": (u"nested", u"lồng"),
    "k_unpinned": (u", %d not pinned", u", %d chưa ghim"),
    "k_unload_adv": (u"Reload it (Manage Links → Reload From) or remove it if it is no longer used.",
                     u"Nạp lại (Manage Links → Reload From) hoặc gỡ bỏ nếu không còn dùng."),
    "k_pin_adv": (u"Pin link instances so they can't be moved by mistake.",
                  u"Ghim (pin) các bản link để không bị di chuyển nhầm."),
    # project
    "p_info": (u"Project information", u"Thông tin dự án"),
    "p_info_adv": (u"Still Revit placeholders: %s. Fill them in (Manage → Project Information): title blocks and exports read them.",
                   u"Còn giá trị mẫu của Revit: %s. Điền lại (Manage → Project Information): khung tên và file xuất dùng các giá trị này."),
    "p_phases": (u"Phases", u"Giai đoạn (phases)"),
    "p_levels": (u"Levels", u"Cao độ (levels)"),
    "p_counts": (u"Counts", u"Số lượng"),
    "p_counts_found": (u"%d sheets · %d views · %d schedules · %d rooms · %d elements",
                       u"%d sheet · %d view · %d bảng thống kê · %d phòng · %d phần tử"),
    # misc
    "fail": (u"check failed", u"lỗi khi kiểm tra"),
    "none": (u"none", u"không có"),
    "skip_disk": (u"not read (disk access off)", u"không đọc (tắt truy cập đĩa)"),
}


def T(lang, key, *a):
    pair = TX.get(key)
    if pair is None:
        s = key
    else:
        s = pair[1] if lang == "vi" else pair[0]
    return s % a if a else s


# ---------------------------------------------------------------- helpers
def _row(rows, status, area, what, found=u"", advice=u"", ids=None, weight=1):
    rows.append({"status": status, "area": area, "what": what, "found": found,
                 "advice": advice if status in ("warn", "bad") else u"",
                 "ids": list(ids or [])[:10], "weight": weight})


def _grade(value, key):
    lo, hi = LIMITS[key]
    if value >= hi:
        return "bad"
    if value >= lo:
        return "warn"
    return "ok"


def _idv(eid):
    try:
        return eid.Value
    except Exception:
        return eid.IntegerValue


def _name(e):
    try:
        return e.Name or u""
    except Exception:
        try:
            p = e.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
            return p.AsString() if p is not None else u""
        except Exception:
            return u""


def _col(doc, cls=None, cat=None):
    c = DB.FilteredElementCollector(doc)
    if cls is not None:
        c = c.OfClass(cls)
    if cat is not None:
        c = c.OfCategory(cat)
    return c


def _user_path(mp):
    try:
        return DB.ModelPathUtils.ConvertModelPathToUserVisiblePath(mp)
    except Exception:
        return u""


def _meters(ft):
    try:
        return DB.UnitUtils.ConvertFromInternalUnits(ft, DB.UnitTypeId.Meters)
    except Exception:
        return ft * 0.3048


def _fmt_int(n):
    return u"{:,}".format(int(n)).replace(u",", u" ")


# ---------------------------------------------------------------- 1. file & worksharing
def check_file(doc, lang, rows, summ, disk=True):
    area = "file"
    path = doc.PathName or u""
    cloud = False
    try:
        cloud = doc.IsModelInCloud
    except Exception:
        pass
    if cloud:
        _row(rows, "info", area, T(lang, "f_path"), T(lang, "f_cloud"))
    elif not path:
        _row(rows, "info", area, T(lang, "f_path"), T(lang, "f_unsaved"))
    else:
        _row(rows, "info", area, T(lang, "f_path"), path)

    on_disk = bool(path) and not cloud
    # size + last saved
    if on_disk and disk:
        try:
            mb = os.path.getsize(path) / 1048576.0
            summ["file_mb"] = round(mb, 1)
            _row(rows, _grade(mb, "file_mb"), area, T(lang, "f_size"), u"%.1f MB" % mb, T(lang, "f_size_adv"), weight=5)
        except Exception as ex:
            _row(rows, "info", area, T(lang, "f_size"), u"%s: %s" % (T(lang, "fail"), ex))
        try:
            t = datetime.datetime.fromtimestamp(os.path.getmtime(path))
            _row(rows, "info", area, T(lang, "f_time"), t.strftime("%Y-%m-%d %H:%M"))
        except Exception:
            pass
    elif on_disk:
        _row(rows, "info", area, T(lang, "f_size"), T(lang, "skip_disk"))

    # saved-in version (reads the file header only)
    running = u"%s" % doc.Application.VersionNumber
    if on_disk and disk:
        try:
            bfi = DB.BasicFileInfo.Extract(path)
            fmt = getattr(bfi, "Format", None) or getattr(bfi, "SavedInVersion", u"") or u""
            fmt = u"%s" % fmt
            old = bool(fmt) and running not in fmt
            summ["saved_in"] = fmt
            _row(rows, "warn" if old else "ok", area, T(lang, "f_ver"),
                 T(lang, "f_ver_old", fmt, running) if old else fmt, T(lang, "f_ver_adv"), weight=2)
        except Exception as ex:
            _row(rows, "info", area, T(lang, "f_ver"), u"%s: %s" % (T(lang, "fail"), ex))

    # central / local / detached
    mode, st = T(lang, "m_plain"), "info"
    if doc.IsWorkshared:
        if doc.IsDetached:
            mode = T(lang, "m_detached")
        else:
            cpath = u""
            try:
                cpath = _user_path(doc.GetWorksharingCentralModelPath())
            except Exception:
                pass
            if cpath and path and os.path.normcase(cpath) == os.path.normcase(path):
                mode, st = T(lang, "m_central"), "bad"
            else:
                mode = T(lang, "m_local", cpath or u"?")
    elif doc.IsDetached:
        mode = T(lang, "m_detached")
    summ["mode"] = mode
    _row(rows, st, area, T(lang, "f_mode"), mode, T(lang, "m_central_adv"), weight=4)

    mod = doc.IsModified
    _row(rows, "warn" if mod else "ok", area, T(lang, "f_mod"),
         T(lang, "f_mod_yes") if mod else T(lang, "f_mod_no"), T(lang, "f_mod_adv"), weight=1)

    # starting view
    try:
        sv = DB.StartingViewSettings.GetStartingViewSettings(doc).ViewId
        v = doc.GetElement(sv) if sv and sv != DB.ElementId.InvalidElementId else None
        if v is None:
            _row(rows, "warn", area, T(lang, "f_start"), T(lang, "f_start_none"), T(lang, "f_start_adv"), weight=2)
        else:
            light = v.ViewType in (DB.ViewType.DraftingView, DB.ViewType.Legend, DB.ViewType.DrawingSheet,
                                   DB.ViewType.Schedule)
            _row(rows, "ok" if light else "warn", area, T(lang, "f_start"), u"%s (%s)" % (_name(v), v.ViewType),
                 T(lang, "f_start_adv"), weight=2)
    except Exception:
        pass

    # worksets
    if doc.IsWorkshared:
        ws_names = {}
        ws_count = {}
        for ws in DB.FilteredWorksetCollector(doc).OfKind(DB.WorksetKind.UserWorkset):
            n = 0
            try:
                n = DB.FilteredElementCollector(doc).WherePasses(DB.ElementWorksetFilter(ws.Id, False)) \
                    .WhereElementIsNotElementType().GetElementCount()
            except Exception:
                pass
            wid = _idv(ws.Id)
            ws_names[wid] = ws.Name
            ws_count[wid] = n
            state = T(lang, "ws_open") if ws.IsOpen else T(lang, "ws_closed")
            if ws.IsEditable:
                state += u", " + T(lang, "ws_edit")
            _row(rows, "info", area, T(lang, "f_ws", ws.Name),
                 T(lang, "f_ws_found", state, n, ws.Owner or u"-"))
        summ["worksets"] = len(ws_names)
        # links sharing a workset with model elements
        per_ws = {}
        for li in _col(doc, DB.RevitLinkInstance):
            per_ws.setdefault(_idv(li.WorksetId), []).append(li)
        bad, ids = [], []
        for wid, lis in per_ws.items():
            if ws_count.get(wid, 0) > len(lis) + 10:
                bad.append(ws_names.get(wid, u"?"))
                for li in lis:
                    ids.append(_idv(li.Id))
        if per_ws:
            _row(rows, "warn" if bad else "ok", area, T(lang, "f_ws_link"),
                 T(lang, "f_ws_link_bad", len(ids), u", ".join(bad)) if bad else u"OK",
                 T(lang, "f_ws_link_adv"), ids, weight=2)


# ---------------------------------------------------------------- 2. size & lag causes
def _count_objects(geo, depth=0):
    """Drawn objects (curves, solids, meshes, ...) in a geometry tree; CAD blocks are nested GeometryInstances."""
    n = 0
    if geo is None or depth > 8:
        return 0
    for g in geo:
        if isinstance(g, DB.GeometryInstance):
            try:
                n += _count_objects(g.GetSymbolGeometry(), depth + 1)
            except Exception:
                pass
        else:
            n += 1
    return n


def check_cad_images(doc, lang, rows, summ, deep=False):
    area = "lag"
    imported, model_wide = [], []
    for ii in _col(doc, DB.ImportInstance):
        if not ii.IsLinked:
            imported.append(ii)
        try:
            if not ii.ViewSpecific:
                model_wide.append(ii)
        except Exception:
            pass
    summ["imported_cad"] = len(imported)
    found = u"%d" % len(imported)
    if imported:
        names = []
        for ii in imported[:5]:
            t = doc.GetElement(ii.GetTypeId())
            ov = doc.GetElement(ii.OwnerViewId) if ii.ViewSpecific else None
            names.append(u"%s%s" % (_name(t), (u" @ " + _name(ov)) if ov is not None else u" @ 3D"))
        found += u": " + u"; ".join(names) + (u" …" if len(imported) > 5 else u"")
    _row(rows, _grade(len(imported), "imported_cad"), area, T(lang, "l_cad"), found, T(lang, "l_cad_adv"),
         [_idv(i.Id) for i in imported], weight=5)
    summ["cad_model_wide"] = len(model_wide)
    if model_wide:
        _row(rows, _grade(len(model_wide), "cad_3d"), area, T(lang, "l_cad3d"),
             u"%d: %s" % (len(model_wide), u"; ".join(_name(doc.GetElement(i.GetTypeId())) for i in model_wide[:5])),
             T(lang, "l_cad3d_adv"), [_idv(i.Id) for i in model_wide], weight=4)
    # size of each imported CAD = drawn objects inside it (deep / sizes scans only: walks the geometry)
    if deep and imported:
        sized = []
        opt = DB.Options()
        for ii in imported:
            try:
                n = _count_objects(ii.get_Geometry(opt))
            except Exception:
                continue
            sized.append((n, ii))
        sized.sort(key=lambda s: -s[0])
        summ["imported_cad_objects"] = [{"name": _name(doc.GetElement(ii.GetTypeId())), "objects": n}
                                        for n, ii in sized[:10]]
        for n, ii in sized[:5]:
            ov = doc.GetElement(ii.OwnerViewId) if ii.ViewSpecific else None
            _row(rows, _grade(n, "cad_objects"), area, T(lang, "l_cadsize", _name(doc.GetElement(ii.GetTypeId()))),
                 T(lang, "l_cadsize_found", _fmt_int(n), _name(ov) if ov is not None else u"3D"),
                 T(lang, "l_cad_adv"), [_idv(ii.Id)], weight=4)

    # raster images
    types = list(_col(doc, DB.ImageType))
    placed = _col(doc, DB.ImageInstance).GetElementCount() if hasattr(DB, "ImageInstance") else 0
    summ["images"] = len(types)
    if types:
        big, big_px, big_wh = None, 0, (0, 0)
        by_mb = []
        for t in types:
            try:
                w, h = int(t.WidthInPixels), int(t.HeightInPixels)
            except Exception:
                continue
            by_mb.append((w * h * 4 / 1048576.0, w, h, t))
            if max(w, h) > big_px:
                big, big_px, big_wh = t, max(w, h), (w, h)
        st = _grade(big_px, "image_px")
        _row(rows, st, area, T(lang, "l_img"),
             T(lang, "l_img_found", len(types), placed, _name(big) if big is not None else u"-", big_wh[0], big_wh[1]),
             T(lang, "l_img_adv"), [_idv(big.Id)] if big is not None else [], weight=3)
        by_mb.sort(key=lambda b: -b[0])
        summ["images_top"] = [{"name": _name(t), "px": [w, h], "mb_est": round(mb, 1)} for mb, w, h, t in by_mb[:10]]
        if by_mb:
            _row(rows, _grade(by_mb[0][0], "image_mb"), area, T(lang, "l_imgsize"),
                 u"; ".join(u"%s %d × %d ≈ %.1f MB" % (_name(t), w, h, mb) for mb, w, h, t in by_mb[:5]),
                 T(lang, "l_img_adv"), [_idv(b[3].Id) for b in by_mb[:5]], weight=3)
    else:
        _row(rows, "ok", area, T(lang, "l_img"), T(lang, "none"))


def check_purge(doc, lang, rows, summ):
    area = "lag"
    if not hasattr(doc, "GetUnusedElements"):
        _row(rows, "info", area, T(lang, "l_purge"), T(lang, "l_purge_na"))
        return set()
    ids = doc.GetUnusedElements(HashSet[DB.ElementId]())
    legend_ids = legend_type_ids(doc)
    by = {}
    out = set()
    kept = 0
    for eid in ids:
        out.add(_idv(eid))
        e = doc.GetElement(eid)
        if e is None:
            continue
        if keep_reason(e, legend_ids):       # AV_ / legend / Autodesk default: kept on purpose, not graded
            kept += 1
            continue
        try:
            k = e.Category.Name if e.Category is not None else e.GetType().Name
        except Exception:
            k = u"?"
        by[k] = by.get(k, 0) + 1
    n = len(out) - kept
    summ["purgeable"] = n
    summ["purgeable_kept"] = kept
    top = sorted(by.items(), key=lambda kv: -kv[1])[:6]
    found = u"%d" % n
    if top:
        found += u" (" + u", ".join(u"%s %d" % kv for kv in top) + u")"
    if kept:
        found += T(lang, "l_purge_kept", kept)
    _row(rows, _grade(n, "purgeable"), area, T(lang, "l_purge"), found, T(lang, "l_purge_adv"), weight=4)
    return out


def check_families(doc, lang, rows, summ, purgeable, deep, ctx=None):
    if ctx is None:
        ctx = {}
    area = "lag"
    fams = list(_col(doc, DB.Family))
    sym_fam = {}
    n_types = 0
    for s in _col(doc, DB.FamilySymbol):
        n_types += 1
        try:
            sym_fam[_idv(s.Id)] = _idv(s.Family.Id)
        except Exception:
            pass
    inst_by_fam = {}
    first_inst = {}
    n_inst = 0
    for fi in _col(doc, DB.FamilyInstance):
        n_inst += 1
        fid = sym_fam.get(_idv(fi.GetTypeId()))
        if fid is None:
            continue
        inst_by_fam[fid] = inst_by_fam.get(fid, 0) + 1
        if fid not in first_inst:
            first_inst[fid] = fi
    summ["families"] = len(fams)
    summ["family_types"] = n_types
    summ["family_instances"] = n_inst
    _row(rows, "info", area, T(lang, "l_fam"), T(lang, "l_fam_found", len(fams), n_types, n_inst))

    inplace = [f for f in fams if f.IsInPlace]
    summ["inplace"] = len(inplace)
    by_cat = {}
    for f in inplace:
        try:
            c = f.FamilyCategory.Name
        except Exception:
            c = u"?"
        by_cat[c] = by_cat.get(c, 0) + 1
    found = u"%d" % len(inplace)
    if by_cat:
        found += u" (" + u", ".join(u"%s %d" % kv for kv in sorted(by_cat.items(), key=lambda kv: -kv[1])[:5]) + u")"
    _row(rows, _grade(len(inplace), "inplace"), area, T(lang, "l_inplace"), found, T(lang, "l_inplace_adv"),
         [_idv(f.Id) for f in inplace], weight=3)

    fam_by_id = {}
    for f in fams:
        fam_by_id[_idv(f.Id)] = f
    top = sorted(inst_by_fam.items(), key=lambda kv: -kv[1])[:8]
    if top:
        _row(rows, "info", area, T(lang, "l_top_fam"),
             u"; ".join(u"%s × %d" % (_name(fam_by_id.get(fid)) if fid in fam_by_id else u"?", n) for fid, n in top))

    ctx["fam_by_id"] = fam_by_id
    ctx["inst_by_fam"] = inst_by_fam
    ctx["weights"] = []
    if not deep:
        _row(rows, "info", area, T(lang, "l_geo"), T(lang, "l_geo_skip"))
        return
    # geometry weight: faces of one instance x number of instances (top 40 by count + all in-place)
    cand = [fid for fid, n in sorted(inst_by_fam.items(), key=lambda kv: -kv[1])[:40]]
    for f in inplace:
        fid = _idv(f.Id)
        if fid not in cand and fid in first_inst:
            cand.append(fid)
    opt = DB.Options()
    opt.DetailLevel = DB.ViewDetailLevel.Fine
    weights = []
    for fid in cand:
        fi = first_inst.get(fid)
        if fi is None:
            continue
        try:
            faces = _count_faces(fi.get_Geometry(opt))
        except Exception:
            continue
        weights.append((faces * inst_by_fam.get(fid, 1), faces, fid))
    weights.sort(key=lambda w: -w[0])
    ctx["weights"] = weights
    summ["geometry_top"] = [{"family": _name(fam_by_id.get(fid)), "faces": fc, "copies": inst_by_fam.get(fid, 1)}
                            for _, fc, fid in weights[:10]]
    for w, fc, fid in weights[:10]:
        st = "warn" if w >= 200000 else "info"
        _row(rows, st, area, u"%s: %s" % (T(lang, "l_geo"), _name(fam_by_id.get(fid))),
             T(lang, "l_geo_found", _fmt_int(fc), inst_by_fam.get(fid, 1), _fmt_int(w)),
             T(lang, "l_geo_adv"), [_idv(first_inst[fid].Id)], weight=3)


def _count_faces(geo, depth=0):
    n = 0
    if geo is None or depth > 6:
        return 0
    for g in geo:
        if isinstance(g, DB.Solid):
            try:
                n += g.Faces.Size
            except Exception:
                pass
        elif isinstance(g, DB.GeometryInstance):
            try:
                n += _count_faces(g.GetInstanceGeometry(), depth + 1)
            except Exception:
                pass
        elif isinstance(g, DB.Mesh):
            try:
                n += int(g.NumTriangles / 2)
            except Exception:
                pass
    return n


def size_candidates(doc, ctx, limit=SIZE_CANDIDATES):
    """Families most likely to be heavy: title blocks (logos / images), most faces per copy, most geometry in
    total, most types, most placed. Loadable + editable only, in that order, max `limit`."""
    fam_by_id = ctx.get("fam_by_id") or {}
    inst = ctx.get("inst_by_fam") or {}
    weights = ctx.get("weights") or []
    tb = DB.ElementId(DB.BuiltInCategory.OST_TitleBlocks)
    out, seen = [], set()

    def add(fid):
        if fid in seen or len(out) >= limit:
            return
        seen.add(fid)
        f = fam_by_id.get(fid)
        try:
            if f is None or f.IsInPlace or not f.IsEditable:
                return
        except Exception:
            return
        out.append(fid)

    ntypes = {}
    for fid, f in fam_by_id.items():
        try:
            ntypes[fid] = f.GetFamilySymbolIds().Count
            if f.FamilyCategory is not None and f.FamilyCategory.Id == tb:
                add(fid)
        except Exception:
            pass
    for w, fc, fid in sorted(weights, key=lambda x: -x[1])[:12]:
        add(fid)
    for w, fc, fid in weights[:12]:
        add(fid)
    for fid, n in sorted(ntypes.items(), key=lambda kv: -kv[1])[:8]:
        add(fid)
    for fid, n in sorted(inst.items(), key=lambda kv: -kv[1]):
        add(fid)
    return out


def _open_family_titles(doc):
    out = set()
    for d in doc.Application.Documents:
        try:
            if d.IsFamilyDocument:
                out.add(d.Title)
        except Exception:
            pass
    return out


def measure_families(doc, fids, progress=None, measure=True, uiapp=None):
    """Opens each family (EditFamily), saves a copy over ONE temp file, reads its size and contents, closes it
    without saving. Families already open in the user's Family Editor are skipped and never closed.
    -> (sizes [{fid, mb, types, cad, images, nested, s}], skipped [(fid, reason)], temp path)"""
    folder = os.path.join(tempfile.gettempdir(), u"NPV_FileStatus")
    if not os.path.isdir(folder):
        os.makedirs(folder)
    path = os.path.join(folder, u"measure.rfa")
    opts = DB.SaveAsOptions()
    opts.OverwriteExistingFile = True
    try:
        opts.MaximumBackups = 1
    except Exception:
        pass
    pre = _open_family_titles(doc)
    sizes, skipped = [], []
    app = doc.Application
    hooked = dlg = False
    try:
        app.FailuresProcessing += _on_family_failures
        hooked = True
    except Exception:
        pass
    if uiapp is not None:
        try:
            uiapp.DialogBoxShowing += _on_family_dialog
            dlg = True
        except Exception:
            pass
    try:
        _measure_loop(doc, fids, progress, measure, path, opts, pre, sizes, skipped)
    finally:
        if hooked:
            try:
                app.FailuresProcessing -= _on_family_failures
            except Exception:
                pass
        if dlg:
            try:
                uiapp.DialogBoxShowing -= _on_family_dialog
            except Exception:
                pass
    return sizes, skipped, path


def _on_family_dialog(sender, args):
    """While families are open for measuring: Revit's 'document warning' box (shown when a family can't be
    opened, e.g. AV_ThangMayCanHo22x25 'Constraints are not satisfied') is answered Cancel, so the family is
    skipped instead of stopping the scan. Other dialogs are left to the user."""
    try:
        if args.DialogId == u"Dialog_Revit_DocWarnDialog":
            args.OverrideResult(2)       # IDCANCEL
    except Exception:
        pass


def _on_family_failures(sender, args):
    """While families are open for measuring: Revit's own warnings / errors raised inside a FAMILY document
    (e.g. 'Constraints are not satisfied' on opening) would show a dialog and stop the scan. Warnings are
    dismissed, errors rolled back, in family documents only; the project's failures are left alone."""
    try:
        fa = args.GetFailuresAccessor()
        if not fa.GetDocument().IsFamilyDocument:
            return
        err = False
        for m in fa.GetFailureMessages():
            if m.GetSeverity() == DB.FailureSeverity.Warning:
                fa.DeleteWarning(m)
            else:
                err = True
        if err:
            args.SetProcessingResult(DB.FailureProcessingResult.ProceedWithRollBack)
    except Exception:
        pass


def _measure_loop(doc, fids, progress, measure, path, opts, pre, sizes, skipped):
    for k, fid in enumerate(fids):
        fam = doc.GetElement(fid)
        if progress is not None:
            try:
                progress(k, len(fids), _name(fam))
            except Exception:
                pass
        t0 = time.time()
        fdoc = None
        try:
            fdoc = doc.EditFamily(fam)
            if fdoc.Title in pre:            # the user's own Family Editor window: don't save, don't close
                fdoc = None
                skipped.append((fid, "open"))
                continue
            info = {"fid": fid, "mb": None, "types": 0, "cad": 0, "images": 0, "nested": 0}
            try:
                info["types"] = fam.GetFamilySymbolIds().Count
                info["cad"] = DB.FilteredElementCollector(fdoc).OfClass(DB.ImportInstance).GetElementCount()
                info["images"] = DB.FilteredElementCollector(fdoc).OfClass(DB.ImageType).GetElementCount()
                info["nested"] = DB.FilteredElementCollector(fdoc).OfClass(DB.Family).GetElementCount()
            except Exception:
                pass
            if measure:
                try:
                    fdoc.SaveAs(path, opts)
                    info["mb"] = os.path.getsize(path) / 1048576.0
                except Exception as ex:          # e.g. agent runs block Save As: keep the contents anyway
                    info["err"] = u"%s" % ex
            info["s"] = round(time.time() - t0, 2)
            sizes.append(info)
        except Exception as ex:
            skipped.append((fid, u"%s" % ex))
        finally:
            if fdoc is not None:
                try:
                    fdoc.Close(False)
                except Exception:
                    pass


def check_family_sizes(doc, lang, rows, summ, ctx, progress=None, measure=True, uiapp=None):
    area = "lag"
    fam_by_id = ctx.get("fam_by_id") or {}
    inst = ctx.get("inst_by_fam") or {}
    fids = size_candidates(doc, ctx)
    sizes, skipped, tmp = measure_families(doc, [DB.ElementId(_int64(f)) for f in fids], progress, measure, uiapp)
    for s in sizes:
        s["fid"] = _idv(s["fid"])
    # biggest first; unmeasured ones by what they hold (CAD / images first), then geometry order
    sizes.sort(key=lambda s: (-(s["mb"] or 0), -(s["cad"] + s["images"])))
    total = sum(s["mb"] or 0 for s in sizes)
    file_mb = summ.get("file_mb")
    if file_mb:
        found = T(lang, "l_fsize_sum_found", len(sizes), total, int(round(100.0 * total / file_mb)), len(skipped))
    else:
        found = T(lang, "l_fsize_sum_nofile", len(sizes), total, len(skipped))
    _row(rows, "info", area, T(lang, "l_fsize_sum"), found)
    summ["family_sizes"] = [{"family": _name(fam_by_id.get(s["fid"])), "mb": round(s["mb"], 2) if s["mb"] else None,
                             "types": s["types"], "placed": inst.get(s["fid"], 0), "cad": s["cad"],
                             "images": s["images"], "nested": s["nested"]} for s in sizes]
    summ["family_sizes_skipped"] = len(skipped)
    for s in sizes[:15]:
        f = fam_by_id.get(s["fid"])
        try:
            cat = f.FamilyCategory.Name
        except Exception:
            cat = u"?"
        inside, adv = [], []
        if s["cad"]:
            inside.append(T(lang, "in_cad", s["cad"]))
            adv.append(T(lang, "adv_cad"))
        if s["images"]:
            inside.append(T(lang, "in_img", s["images"]))
            adv.append(T(lang, "adv_img"))
        if s["nested"] >= 10:
            inside.append(T(lang, "in_nest", s["nested"]))
            adv.append(T(lang, "adv_nest"))
        if s["types"] >= 30:
            adv.append(T(lang, "adv_types"))
        if not adv:
            adv.append(T(lang, "adv_geo"))
        mb = s["mb"] or 0.0
        st = _grade(mb, "family_mb") if s["mb"] is not None else ("warn" if (s["cad"] or s["images"]) else "info")
        found = T(lang, "l_fsize_found", mb, cat, s["types"], inst.get(s["fid"], 0),
                  T(lang, "l_fsize_inside", u", ".join(inside)) if inside else u"")
        if s["mb"] is None:
            found = T(lang, "fs_nomb") + found[found.index(u" · "):]
        _row(rows, st, area, T(lang, "l_fsize", _name(f)), found,
             T(lang, "adv_fam", u"; ".join(adv)), [s["fid"]], weight=4)
    for fid, why in skipped:
        _row(rows, "info", area, T(lang, "l_fsize", _name(doc.GetElement(fid))),
             T(lang, "fs_skip_open") if why == "open" else T(lang, "fs_skip_err", why[:150]))


def _int64(v):
    try:
        from System import Int64
        return Int64(v)
    except Exception:
        return v


def check_groups_options(doc, lang, rows, summ):
    area = "lag"
    gtypes = list(_col(doc, DB.GroupType))
    n_groups = 0
    unused = 0
    big = []
    for gt in gtypes:
        try:
            gs = list(gt.Groups)
        except Exception:
            gs = []
        n_groups += len(gs)
        if not gs:
            unused += 1
            continue
        try:
            m = gs[0].GetMemberIds().Count
        except Exception:
            m = 0
        big.append((m * len(gs), m, len(gs), gt))
    summ["group_types"] = len(gtypes)
    summ["groups"] = n_groups
    _row(rows, "info", area, T(lang, "l_groups"), T(lang, "l_groups_found", len(gtypes), unused, n_groups))
    big.sort(key=lambda b: -b[0])
    if big:
        w = big[0][0]
        _row(rows, _grade(w, "group_members"), area, T(lang, "l_biggroup"),
             u"; ".join(u"%s: %d × %d" % (_name(b[3]), b[1], b[2]) for b in big[:5]),
             T(lang, "l_biggroup_adv"), [_idv(b[3].Id) for b in big[:5]], weight=2)

    opts = list(_col(doc, DB.DesignOption))
    summ["design_options"] = len(opts)
    _row(rows, "warn" if opts else "ok", area, T(lang, "l_dopt"),
         u"%d" % len(opts) + ((u": " + u", ".join(_name(o) for o in opts[:6])) if opts else u""),
         T(lang, "l_dopt_adv"), weight=1)


def check_elements(doc, lang, rows, summ):
    area = "lag"
    total = DB.FilteredElementCollector(doc).WhereElementIsNotElementType().GetElementCount()
    summ["elements"] = total
    counts = []
    for c in doc.Settings.Categories:
        try:
            n = DB.FilteredElementCollector(doc).OfCategoryId(c.Id).WhereElementIsNotElementType().GetElementCount()
        except Exception:
            continue
        if n:
            counts.append((n, c.Name))
    counts.sort(key=lambda x: -x[0])
    summ["elements_top"] = [{"category": nm, "count": n} for n, nm in counts[:15]]
    _row(rows, "info", area, T(lang, "l_elems"),
         u"%s: " % _fmt_int(total) + u"; ".join(u"%s %s" % (nm, _fmt_int(n)) for n, nm in counts[:15]))

    # patterns / line styles from CAD
    def _cad(nm):
        u = (nm or u"").upper()
        return u.startswith(u"IMPORT") or u"IMPORT-" in u or u.startswith(u"DWG") or u.startswith(u"$")
    lp = len([e for e in _col(doc, DB.LinePatternElement) if _cad(_name(e))])
    fp = len([e for e in _col(doc, DB.FillPatternElement) if _cad(_name(e))])
    ls = 0
    try:
        lines = doc.Settings.Categories.get_Item(DB.BuiltInCategory.OST_Lines)
        for sc in lines.SubCategories:
            if _cad(sc.Name):
                ls += 1
    except Exception:
        pass
    n = lp + fp + ls
    summ["import_patterns"] = n
    _row(rows, _grade(n, "import_patterns"), area, T(lang, "l_pat"), T(lang, "l_pat_found", lp, fp, ls),
         T(lang, "l_pat_adv"), weight=1)


SKIP_VT = None


def _graphic_view(v):
    global SKIP_VT
    if SKIP_VT is None:
        SKIP_VT = set()
        for nm in ("ProjectBrowser", "SystemBrowser", "Internal", "Undefined", "DrawingSheet", "Schedule",
                   "ColumnSchedule", "PanelSchedule", "Report", "CostReport", "LoadsReport",
                   "PresureLossReport", "Walkthrough"):
            vt = getattr(DB.ViewType, nm, None)
            if vt is not None:
                SKIP_VT.add(vt)
    return (not v.IsTemplate) and v.ViewType not in SKIP_VT


def check_views(doc, lang, rows, summ):
    area = "lag"
    on_sheet = set()
    for vp in _col(doc, DB.Viewport):
        on_sheet.add(_idv(vp.ViewId))
    views, off, copies, notpl = [], [], [], 0
    n_sched = 0
    for v in _col(doc, DB.View):
        try:
            if v.IsTemplate:
                continue
            if v.ViewType == DB.ViewType.Schedule:
                n_sched += 1
                continue
            if not _graphic_view(v):
                continue
        except Exception:
            continue
        views.append(v)
        if _idv(v.Id) not in on_sheet:
            off.append(v)
        nm = (_name(v) or u"").lower()
        if u"copy" in nm:
            copies.append(v)
        try:
            if v.ViewTemplateId == DB.ElementId.InvalidElementId and v.ViewType != DB.ViewType.Legend \
                    and v.ViewType != DB.ViewType.DraftingView:
                notpl += 1
        except Exception:
            pass
    sheets = _col(doc, DB.ViewSheet).GetElementCount()
    n = len(views)
    pct = int(round(100.0 * len(off) / n)) if n else 0
    summ["views"] = n
    summ["views_off_sheets"] = len(off)
    summ["sheets"] = sheets
    summ["schedules"] = n_sched
    _row(rows, _grade(pct, "views_off_pct"), area, T(lang, "l_views"), T(lang, "l_views_found", len(off), n, pct),
         T(lang, "l_views_adv"), weight=2)
    _row(rows, _grade(len(copies), "copy_views"), area, T(lang, "l_copy"), u"%d" % len(copies),
         T(lang, "l_copy_adv"), [_idv(v.Id) for v in copies], weight=1)
    _row(rows, "info", area, T(lang, "l_notpl"), u"%d" % notpl)


# ---------------------------------------------------------------- 3. model health
def check_warnings(doc, lang, rows, summ):
    area = "health"
    ws = list(doc.GetWarnings())
    summ["warnings"] = len(ws)
    _row(rows, _grade(len(ws), "warnings"), area, T(lang, "h_warn"), u"%d" % len(ws), T(lang, "h_warn_adv"), weight=4)
    groups = {}
    for w in ws:
        try:
            t = w.GetDescriptionText()
        except Exception:
            t = u"?"
        g = groups.setdefault(t, [0, []])
        g[0] += 1
        if len(g[1]) < 10:
            try:
                for eid in w.GetFailingElements():
                    g[1].append(_idv(eid))
            except Exception:
                pass
    top = sorted(groups.items(), key=lambda kv: -kv[1][0])[:10]
    summ["warnings_top"] = [{"text": t, "count": g[0]} for t, g in top]
    for t, g in top:
        _row(rows, "info", area, t, T(lang, "h_warn_type", g[0]), u"", g[1])


def check_rooms(doc, lang, rows, summ):
    area = "health"
    placed = unplaced = notenc = 0
    bad_ids = []
    for r in _col(doc, None, DB.BuiltInCategory.OST_Rooms).WhereElementIsNotElementType():
        try:
            a = r.Area
            loc = r.Location
        except Exception:
            continue
        if loc is None:
            unplaced += 1
            bad_ids.append(_idv(r.Id))
        elif a <= 1e-9:
            notenc += 1
            bad_ids.append(_idv(r.Id))
        else:
            placed += 1
    summ["rooms"] = placed
    summ["rooms_unplaced"] = unplaced
    summ["rooms_not_enclosed"] = notenc
    if placed + unplaced + notenc == 0:
        _row(rows, "info", area, T(lang, "h_rooms"), T(lang, "none"))
        return
    _row(rows, _grade(unplaced + notenc, "rooms_bad"), area, T(lang, "h_rooms"),
         T(lang, "h_rooms_found", placed, unplaced, notenc), T(lang, "h_rooms_adv"), bad_ids, weight=1)


# ---------------------------------------------------------------- 4. links
def _status_text(lang, st):
    s = u"%s" % st
    if s == "Loaded":
        return T(lang, "k_loaded"), "ok"
    if s in ("NotFound", "Invalid"):
        return T(lang, "k_notfound"), "bad"
    if s in ("InClosedWorkset", "LocallyUnloaded"):      # unloaded on purpose by this user
        return T(lang, "k_unloaded") + u" (%s)" % s, "warn"
    return T(lang, "k_unloaded") + u" (%s)" % s, "bad"


def check_links(doc, lang, rows, summ):
    area = "links"
    n_links = n_bad = 0
    # Revit + IFC links
    inst_by_type = {}
    for li in _col(doc, DB.RevitLinkInstance):
        inst_by_type.setdefault(_idv(li.GetTypeId()), []).append(li)
    for lt in _col(doc, DB.RevitLinkType):
        n_links += 1
        try:
            st = lt.GetLinkedFileStatus()
        except Exception:
            st = "Loaded" if DB.RevitLinkType.IsLoaded(doc, lt.Id) else "Unloaded"
        stxt, grade = _status_text(lang, st)
        path = u""
        try:
            path = _user_path(lt.GetExternalFileReference().GetAbsolutePath())
        except Exception:
            pass
        lis = inst_by_type.get(_idv(lt.Id), [])
        unpinned = len([li for li in lis if not li.Pinned])
        kind = T(lang, "k_ifc") if u".ifc" in (_name(lt) or u"").lower() else T(lang, "k_rvt")
        att = T(lang, "k_overlay") if lt.AttachmentType == DB.AttachmentType.Overlay else T(lang, "k_attach")
        if lt.IsNestedLink:
            att += u", " + T(lang, "k_nested")
        found = T(lang, "k_found", stxt, att, len(lis), T(lang, "k_unpinned", unpinned) if unpinned else u"", path)
        if grade == "bad":
            n_bad += 1
            adv = T(lang, "k_unload_adv")
        elif unpinned:
            grade, adv = "warn", T(lang, "k_pin_adv")
        else:
            adv = u""
        _row(rows, grade, area, u"%s: %s" % (kind, _name(lt)), found, adv, [_idv(li.Id) for li in lis], weight=3)

    # CAD links
    cad_inst = {}
    for ii in _col(doc, DB.ImportInstance):
        if ii.IsLinked:
            cad_inst.setdefault(_idv(ii.GetTypeId()), []).append(ii)
    for ct in _col(doc, DB.CADLinkType):
        try:
            if not ct.IsExternalFileReference():
                continue
            ref = ct.GetExternalFileReference()
            st = ref.GetLinkedFileStatus()
            path = _user_path(ref.GetAbsolutePath())
        except Exception:
            continue
        n_links += 1
        stxt, grade = _status_text(lang, st)
        lis = cad_inst.get(_idv(ct.Id), [])
        unpinned = len([i for i in lis if not i.Pinned])
        found = T(lang, "k_found", stxt, u"DWG", len(lis), T(lang, "k_unpinned", unpinned) if unpinned else u"", path)
        adv = u""
        if grade == "bad":
            n_bad += 1
            adv = T(lang, "k_unload_adv")
        _row(rows, grade, area, u"%s: %s" % (T(lang, "k_cad"), _name(ct)), found, adv, [_idv(i.Id) for i in lis],
             weight=2)

    # linked images / PDFs
    for t in _col(doc, DB.ImageType):
        try:
            if u"%s" % t.Source != "Link":
                continue
            ref = t.GetExternalFileReference()
            st = ref.GetLinkedFileStatus()
            path = _user_path(ref.GetAbsolutePath())
        except Exception:
            continue
        n_links += 1
        stxt, grade = _status_text(lang, st)
        if grade == "bad":
            n_bad += 1
        _row(rows, grade, area, u"%s: %s" % (T(lang, "k_img"), _name(t)), u"%s · %s" % (stxt, path),
             T(lang, "k_unload_adv"), [_idv(t.Id)], weight=1)

    summ["links"] = n_links
    summ["links_bad"] = n_bad
    if n_links == 0:
        _row(rows, "info", area, T(lang, "k_none"), u"")


# ---------------------------------------------------------------- 5. project summary
PI_FIELDS = (("Name", u"Project Name"), ("Number", u"Project Number"), ("ClientName", u"Client"),
             ("Status", u"Status"), ("Address", u"Address"), ("BuildingName", u"Building"),
             ("Author", u"Author"), ("OrganizationName", u"Organization"), ("IssueDate", u"Issue Date"))
# Revit's own template placeholder values (left unfilled)
PI_DEFAULTS = (u"Project Name", u"Owner", u"Project Status", u"Enter address here", u"Issue Date",
               u"Author", u"Organization Name", u"Building Name", u"Client Name")


def check_project(doc, lang, rows, summ):
    area = "project"
    pi = doc.ProjectInformation
    parts = []
    for attr, label in PI_FIELDS:
        try:
            v = getattr(pi, attr)
        except Exception:
            v = None
        if v:
            parts.append(u"%s: %s" % (label, (u"%s" % v).replace(u"\r", u" ").replace(u"\n", u" ")))
    placeholders = []
    for attr, label in PI_FIELDS:
        try:
            v = (u"%s" % (getattr(pi, attr) or u"")).strip()
        except Exception:
            continue
        if v in PI_DEFAULTS:
            placeholders.append(label)
    _row(rows, "warn" if placeholders else "info", area, T(lang, "p_info"), u"; ".join(parts) or T(lang, "none"),
         T(lang, "p_info_adv", u", ".join(placeholders)), weight=1)
    phases = [_name(p) for p in doc.Phases]
    _row(rows, "info", area, T(lang, "p_phases"), u"%d: %s" % (len(phases), u", ".join(phases)))
    lv = sorted(_col(doc, DB.Level), key=lambda l: l.Elevation)
    summ["levels"] = len(lv)
    _row(rows, "info", area, T(lang, "p_levels"),
         u"%d: " % len(lv) + u"; ".join(u"%s %+.2f m" % (_name(l), _meters(l.Elevation)) for l in lv))
    _row(rows, "info", area, T(lang, "p_counts"),
         T(lang, "p_counts_found", summ.get("sheets", 0), summ.get("views", 0), summ.get("schedules", 0),
           summ.get("rooms", 0), summ.get("elements", 0)))


# ---------------------------------------------------------------- run
def run(doc, lang="en", deep=False, disk=True, progress=None, sizes=False, measure=True, uiapp=None):
    """progress(step_index, n_steps, name) is called before each check (for a progress bar); optional.
    sizes=True (implies deep) measures the candidate families' saved size; measure=False opens / reads them
    without saving the temp copy (for agent tests, where Save As is blocked)."""
    rows, summ, timings = [], {}, {}
    purge = set()
    ctx = {}
    if sizes:
        deep = True

    def fam_sizes():
        if not sizes:
            _row(rows, "info", "lag", T(lang, "l_fsize_sum"), T(lang, "fs_none"))
            return
        sub = None
        if progress is not None:
            def sub(i, n, nm):
                progress(i, n, u"%s %d/%d" % (nm, i + 1, n))
        check_family_sizes(doc, lang, rows, summ, ctx, sub, measure, uiapp)

    steps = [
        ("file", lambda: check_file(doc, lang, rows, summ, disk)),
        ("cad_images", lambda: check_cad_images(doc, lang, rows, summ, deep)),
        ("purge", None),
        ("families", lambda: check_families(doc, lang, rows, summ, purge, deep, ctx)),
        ("family_sizes", fam_sizes),
        ("groups", lambda: check_groups_options(doc, lang, rows, summ)),
        ("elements", lambda: check_elements(doc, lang, rows, summ)),
        ("views", lambda: check_views(doc, lang, rows, summ)),
        ("warnings", lambda: check_warnings(doc, lang, rows, summ)),
        ("rooms", lambda: check_rooms(doc, lang, rows, summ)),
        ("links", lambda: check_links(doc, lang, rows, summ)),
        ("project", lambda: check_project(doc, lang, rows, summ)),
    ]
    area_of = {"file": "file", "cad_images": "lag", "purge": "lag", "families": "lag", "family_sizes": "lag",
               "groups": "lag",
               "elements": "lag", "views": "lag", "warnings": "health", "rooms": "health", "links": "links",
               "project": "project"}
    t_all = time.time()
    for k, (name, fn) in enumerate(steps):
        if progress is not None:
            try:
                progress(k, len(steps), name)
            except Exception:
                pass
        t0 = time.time()
        try:
            if name == "purge":
                purge.update(check_purge(doc, lang, rows, summ))
            else:
                fn()
        except Exception as ex:
            _row(rows, "info", area_of[name], u"%s (%s)" % (T(lang, "fail"), name), u"%s" % ex)
        timings[name] = round(time.time() - t0, 2)
    timings["total"] = round(time.time() - t_all, 2)

    counts = {"ok": 0, "warn": 0, "bad": 0}
    for r in rows:
        if r["status"] in counts:
            counts[r["status"]] += 1
    order = {"bad": 0, "warn": 1}
    top = [r for r in rows if r["status"] in order and r["advice"]]
    top.sort(key=lambda r: (order[r["status"]], -r["weight"]))
    summ["deep"] = bool(deep)
    summ["sizes"] = bool(sizes)
    summ["title"] = doc.Title
    summ["date"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    summ["revit"] = u"%s" % doc.Application.VersionNumber
    return {"version": VERSION, "rows": rows, "counts": counts, "top": top[:5], "summary": summ,
            "timings": timings}


# ---------------------------------------------------------------- clean-up (CHANGES the model)
# Kept, never deleted (user choice 2026-11-17 + company rule R3):
KEEP_PREFIXES = (u"AV_", u"AV-", u"AV ")
# Names that mark an Autodesk default type: same list as 06_qa-check\check_standard*.py (R3). Edit both.
DEFAULT_PATTERNS = [
    "Generic", "Exterior -", "Interior -", "Basic Wall", "Foundation", "Retaining -",
    "Linear Dimension Style", "Diameter Dimension Style", "Radial Dimension Style", "Angular Dimension Style",
    "Architectural ", "Structural ", "Site Plan", "Site Section", "Export to Civil",
    "Sloped Glazing", "Grid", "Render Material", "Default", "Target (Project)",
]
MAX_PASSES = 6


def _is_cad_name(nm):
    u = (nm or u"").upper()
    return u.startswith(u"IMPORT") or u"IMPORT-" in u or u.startswith(u"DWG") or u.startswith(u"$")


def legend_type_ids(doc):
    """Ids of types (and their families) shown by Legend Components placed in legend views. Kept on purpose:
    a type shown only in a legend may count as unused, and purging it would empty the legend.
    (G19 has no placed legend components; its 201 'Legend Components' are hidden per-type records.)"""
    out = set()
    for e in _col(doc, None, DB.BuiltInCategory.OST_LegendComponents).WhereElementIsNotElementType():
        try:
            tid = e.get_Parameter(DB.BuiltInParameter.LEGEND_COMPONENT).AsElementId()
            t = doc.GetElement(tid)
            if t is None:
                continue
            out.add(_idv(tid))
            fam = getattr(t, "Family", None)
            if fam is not None:
                out.add(_idv(fam.Id))
        except Exception:
            pass
    return out


def keep_reason(e, legend_ids=None):
    """'av' (company item), 'legend' (shown in a legend), 'default' (Autodesk default type / material /
    template, rule R3) or None."""
    if legend_ids and _idv(e.Id) in legend_ids:
        return "legend"
    nm = _name(e) or u""
    names = [nm]
    try:
        if isinstance(e, DB.FamilySymbol):
            names.append(e.Family.Name or u"")
    except Exception:
        pass
    for n in names:
        if n.upper().startswith(tuple(p.upper() for p in KEEP_PREFIXES)):
            return "av"
    if _is_cad_name(nm):
        return None
    is_type = isinstance(e, (DB.ElementType, DB.Family, DB.Material))
    try:
        is_type = is_type or (isinstance(e, DB.View) and e.IsTemplate)
    except Exception:
        pass
    if is_type:
        for p in DEFAULT_PATTERNS:
            if p in nm:
                return "default"
    return None


def _kind(e):
    try:
        if e.Category is not None:
            return e.Category.Name
    except Exception:
        pass
    try:
        return e.GetType().Name
    except Exception:
        return u"?"


def _swallower():
    """IFailuresPreprocessor that dismisses warnings (errors still roll the transaction back). Cached on sys:
    pythonnet registers a .NET subclass once per Revit session."""
    import sys
    cls = getattr(sys, "_av_file_status_swallower", None)
    if cls is None:
        class _AvFsSwallower(DB.IFailuresPreprocessor):
            __namespace__ = "AVFileStatus"

            def PreprocessFailures(self, fa):
                try:
                    for m in fa.GetFailureMessages():
                        if m.GetSeverity() == DB.FailureSeverity.Warning:
                            fa.DeleteWarning(m)
                except Exception:
                    pass
                return DB.FailureProcessingResult.Continue
        cls = _AvFsSwallower
        sys._av_file_status_swallower = cls
    return cls()


def _used_line_patterns(doc):
    """Line pattern ids in use: every category / sub-category / CAD layer style (projection + cut), category and
    filter overrides of every view and template, ElementId parameters of every type (grid ends etc.).
    Not checked: per-element overrides in views (those lines would show Solid after the delete)."""
    used = set()
    inv = DB.ElementId.InvalidElementId

    def addp(pid):
        try:
            if pid is not None and pid != inv:
                used.add(_idv(pid))
        except Exception:
            pass
    cats = []
    for c in doc.Settings.Categories:
        cats.append(c)
        try:
            for sc in c.SubCategories:
                cats.append(sc)
        except Exception:
            pass
    for c in cats:
        for gst in (DB.GraphicsStyleType.Projection, DB.GraphicsStyleType.Cut):
            try:
                addp(c.GetLinePatternId(gst))
            except Exception:
                pass
    for gs in _col(doc, DB.GraphicsStyle):          # includes CAD link / import layers
        try:
            addp(gs.GraphicsStyleCategory.GetLinePatternId(gs.GraphicsStyleType))
        except Exception:
            pass
    top_ids = [c.Id for c in doc.Settings.Categories]
    for v in _col(doc, DB.View):
        try:
            if v.ViewType in (DB.ViewType.ProjectBrowser, DB.ViewType.SystemBrowser, DB.ViewType.Internal):
                continue
        except Exception:
            continue
        for cid in top_ids:
            try:
                o = v.GetCategoryOverrides(cid)
                addp(o.ProjectionLinePatternId)
                addp(o.CutLinePatternId)
            except Exception:
                pass
        try:
            for fid in v.GetFilters():
                o = v.GetFilterOverrides(fid)
                addp(o.ProjectionLinePatternId)
                addp(o.CutLinePatternId)
        except Exception:
            pass
    for t in DB.FilteredElementCollector(doc).WhereElementIsElementType():
        try:
            for p in t.Parameters:
                if p.StorageType == DB.StorageType.ElementId:
                    addp(p.AsElementId())
        except Exception:
            pass
    return used


def cad_candidates(doc):
    """IMPORT- line styles (sub-categories of Lines) no line uses, then IMPORT- line patterns nothing uses.
    -> ([(ElementId, name, kind)], n_kept_in_use)"""
    out, kept = [], 0
    used_styles = set()
    for c in _col(doc, DB.CurveElement):
        try:
            used_styles.add(_idv(c.LineStyle.GraphicsStyleCategory.Id))
        except Exception:
            pass
    try:
        lines = doc.Settings.Categories.get_Item(DB.BuiltInCategory.OST_Lines)
        for sc in lines.SubCategories:
            if _is_cad_name(sc.Name):
                if _idv(sc.Id) in used_styles:
                    kept += 1
                else:
                    out.append((sc.Id, sc.Name, u"Line style"))
    except Exception:
        pass
    used = _used_line_patterns(doc)
    for lp in _col(doc, DB.LinePatternElement):
        nm = _name(lp)
        if _is_cad_name(nm):
            if _idv(lp.Id) in used:
                kept += 1
            else:
                out.append((lp.Id, nm, u"Line pattern"))
    return out, kept


def _delete(doc, todo, res, title):
    """Deletes [(ElementId, name, kind)] in one transaction (warnings dismissed); falls back to one by one."""
    from System.Collections.Generic import List
    t = DB.Transaction(doc, title)
    fho = t.GetFailureHandlingOptions()
    fho.SetFailuresPreprocessor(_swallower())
    t.SetFailureHandlingOptions(fho)
    t.Start()
    gone, done, failed = 0, [], []
    try:
        ids = List[DB.ElementId]()
        for eid, nm, kd in todo:
            ids.Add(eid)
        try:
            gone = doc.Delete(ids).Count
            done = list(todo)
        except Exception:
            for eid, nm, kd in todo:
                if doc.GetElement(eid) is None:
                    continue                # already removed with an earlier one
                try:
                    gone += doc.Delete(eid).Count
                    done.append((eid, nm, kd))
                except Exception as ex:
                    failed.append((eid, nm, kd, u"%s" % ex))
        st = t.Commit()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    if st != DB.TransactionStatus.Committed:
        for eid, nm, kd in done:
            failed.append((eid, nm, kd, u"rolled back by Revit"))
        for f in failed:
            res["failed"].append({"id": _idv(f[0]), "name": f[1], "kind": f[2], "why": f[3]})
        return [], failed
    res["also"] += max(0, gone - len(done))
    for eid, nm, kd in done:
        res["deleted"].append({"id": _idv(eid), "name": nm, "kind": kd})
    for f in failed:
        res["failed"].append({"id": _idv(f[0]), "name": f[1], "kind": f[2], "why": f[3]})
    return done, failed


def _placed_snapshot(doc):
    """{id: (category, in_group)} of every non-type element with a model / annotation category: what a user
    would call 'placed'. Used to prove the clean-up removes nothing placed (or to list what it would)."""
    snap = {}
    ok_types = (DB.CategoryType.Model, DB.CategoryType.Annotation)
    inv = DB.ElementId.InvalidElementId
    for e in DB.FilteredElementCollector(doc).WhereElementIsNotElementType():
        try:
            c = e.Category
            if c is None or c.CategoryType not in ok_types:
                continue
            # hidden helper records (plain Element, in no view): e.g. one 'Legend Components' record per type,
            # removed with its type and never visible (G19: 201, while the model has 0 placed legend components)
            if e.GetType().Name == "Element" and not e.ViewSpecific:
                continue
            snap[_idv(e.Id)] = (c.Name, e.GroupId != inv)
        except Exception:
            pass
    return snap


def _lost_placed(doc, snap, requested):
    lost = []
    for k, (cat, in_group) in snap.items():
        if k in requested:
            continue
        try:
            gone = doc.GetElement(DB.ElementId(_int64(k))) is None
        except Exception:
            gone = False
        if gone:
            lost.append({"id": k, "kind": cat, "in_group": in_group})
    return lost


def cleanup(doc, actions, commit=False, progress=None):
    """actions: subset of ("purge", "cad"). commit=False = preview, everything rolled back.
    -> {"deleted": [{id, name, kind}], "also": n removed with them, "kept": [{id, name, kind, why}],
        "cad_in_use": n, "failed": [...], "passes": n, "committed": bool, "s": seconds}"""
    t0 = time.time()
    res = {"deleted": [], "also": 0, "kept": [], "failed": [], "passes": 0, "cad_in_use": 0, "committed": False,
           "lost_placed": []}
    if doc.IsReadOnly:
        raise Exception("read-only document")
    snap = _placed_snapshot(doc)
    res["placed_checked"] = len(snap)
    tg = DB.TransactionGroup(doc, u"AV File status: clean up")
    tg.Start()
    try:
        skip = set()
        legend_ids = legend_type_ids(doc)
        if "purge" in actions and hasattr(doc, "GetUnusedElements"):
            for p in range(MAX_PASSES):
                if progress is not None:
                    try:
                        progress(p, MAX_PASSES, u"purge %d" % (p + 1))
                    except Exception:
                        pass
                todo = []
                for eid in doc.GetUnusedElements(HashSet[DB.ElementId]()):
                    k = _idv(eid)
                    if k in skip:
                        continue
                    e = doc.GetElement(eid)
                    if e is None:
                        continue
                    why = keep_reason(e, legend_ids)
                    if why:
                        skip.add(k)
                        res["kept"].append({"id": k, "name": _name(e), "kind": _kind(e), "why": why})
                        continue
                    todo.append((eid, _name(e), _kind(e)))
                if not todo:
                    break
                done, failed = _delete(doc, todo, res, u"AV File status: purge %d" % (p + 1))
                for f in failed:
                    skip.add(_idv(f[0]))
                res["passes"] += 1
                if not done:
                    break
        if "cad" in actions:
            if progress is not None:
                try:
                    progress(MAX_PASSES - 1, MAX_PASSES, u"CAD")
                except Exception:
                    pass
            todo, in_use = cad_candidates(doc)
            res["cad_in_use"] = in_use
            if todo:
                _delete(doc, todo, res, u"AV File status: CAD leftovers")
        requested = set(d["id"] for d in res["deleted"])
        res["lost_placed"] = _lost_placed(doc, snap, requested)
        if commit:
            tg.Assimilate()
            res["committed"] = True
        else:
            tg.RollBack()
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise
    res["s"] = round(time.time() - t0, 1)
    return res


def cleanup_summary(res, n=12):
    """{kind: count} of deleted and kept items (biggest first) for the report."""
    def by_kind(items):
        d = {}
        for it in items:
            d[it["kind"]] = d.get(it["kind"], 0) + 1
        return sorted(d.items(), key=lambda kv: -kv[1])[:n]
    kept_av = len([k for k in res["kept"] if k["why"] == "av"])
    kept_leg = len([k for k in res["kept"] if k["why"] == "legend"])
    return {"deleted": by_kind(res["deleted"]), "kept": by_kind(res["kept"]), "kept_av": kept_av,
            "kept_legend": kept_leg, "kept_default": len(res["kept"]) - kept_av - kept_leg,
            "lost": by_kind(res.get("lost_placed") or [])}


# ---------------------------------------------------------------- saving
def out_root():
    """revit-tools\\23_file-status (lib sits in revit-tools\\11_pyrevit\\AV_Tools.extension\\lib)."""
    here = os.path.dirname(os.path.abspath(__file__))
    skill = os.path.normpath(os.path.join(here, u"..", u"..", u".."))
    return os.path.join(skill, u"23_file-status")


def _safe(s):
    bad = u'<>:"/\\|?*'
    out = u"".join(u"_" if ch in bad or ord(ch) < 32 else ch for ch in (s or u"model"))
    return out.strip().strip(u".")[:60] or u"model"


def next_folder(root, title):
    """New numbered folder NN_<model>_<YYYYMMDD-HHMM> in root, numbering continued from what is there."""
    if not os.path.isdir(root):
        os.makedirs(root)
    hi = 0
    for nm in os.listdir(root):
        head = nm[:2]
        if len(nm) > 2 and nm[2] == u"_" and head.isdigit():
            hi = max(hi, int(head))
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M")
    path = os.path.join(root, u"%02d_%s_%s" % (hi + 1, _safe(title), stamp))
    os.makedirs(path)
    return path


def save_summary(folder, res):
    import io
    import json
    data = {"version": res["version"], "counts": res["counts"], "summary": res["summary"],
            "timings": res["timings"]}
    s = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True)
    if not isinstance(s, type(u"")):
        s = s.decode("utf-8")
    p = os.path.join(folder, u"summary.json")
    f = io.open(p, "w", encoding="utf-8")
    try:
        f.write(s)
    finally:
        f.close()
    return p
