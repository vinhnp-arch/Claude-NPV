# -*- coding: utf-8 -*-
"""
Texts of the Dàn trang hoàn thiện tool in English and Vietnamese.
T(lang, key, *args) -> text in "en" or "vi" (falls back to English), filled with % args.
Python 2/3 compatible (the button runs IronPython 2.7).
"""

LANGS = ("en", "vi")

TEXT = {
    # ---------------- window ----------------
    "lang_label": (u"Language:", u"Ngôn ngữ:"),
    "sec1": (u"1. Views on each sheet (same for every sheet)",
             u"1. Các view trên mỗi sheet (giống nhau cho mọi sheet)"),
    "col_type": (u"Type", u"Loại"),
    "col_name": (u"Name (added after the callout name)", u"Tên (thêm sau tên callout)"),
    "col_tpl": (u"View template (optional)", u"View template (không bắt buộc)"),
    "type_plan": (u"Floor plan", u"Mặt bằng"),
    "type_ceiling": (u"Ceiling plan", u"Mặt bằng trần"),
    "scale": (u"Scale  1 :", u"Tỉ lệ  1 :"),
    "scale_hint": (u"Views without a template get this scale. A template that sets its own scale overrides it. "
                   u"Sheets with 3 views use rows 1-3.",
                   u"View không có template dùng tỉ lệ này. Template có tỉ lệ riêng sẽ ghi đè. "
                   u"Sheet 3 view dùng dòng 1-3."),
    "crop_border": (u"Crop border on sheet:", u"Viền crop trên sheet:"),
    "no_change": (u"(no change)", u"(giữ nguyên)"),
    "solid": (u"Solid", u"Nét liền"),
    "none_tpl": (u"(none - add later)", u"(không có - thêm sau)"),
    "sec2": (u"2. Sheets: one row = one callout = one new sheet",
             u"2. Sheet: mỗi dòng = một callout = một sheet mới"),
    "titleblock": (u"Title block:", u"Khung tên:"),
    "area_auto": (u"Drawing area %d × %d mm (found in the title block)",
                  u"Vùng vẽ %d × %d mm (đọc từ khung tên)"),
    "area_default": (u"Drawing area not found in this title block: the FPT P5 A1 area is used (%d × %d mm). Cần xác nhận lại",
                     u"Không đọc được vùng vẽ của khung tên này: dùng vùng của khung FPT P5 A1 (%d × %d mm). Cần xác nhận lại"),
    "h_callout": (u"Callout", u"Callout"),
    "h_views": (u"Views", u"Số view"),
    "h_number": (u"Sheet number", u"Số hiệu sheet"),
    "h_name": (u"Sheet name", u"Tên sheet"),
    "all_sheets": (u"  All sheets  (tick = same for all) →", u"  Tất cả sheet  (tích = giống nhau) →"),
    "same_tip": (u"Same for all sheets", u"Giống nhau cho mọi sheet"),
    "btn_add": (u"+ Add sheet", u"+ Thêm sheet"),
    "btn_add_active": (u"+ Add callouts on the active view", u"+ Thêm các callout trên view đang mở"),
    "btn_number": (u"Number down from row 1 (sheet number, STT)",
                   u"Đánh số tiếp từ dòng 1 (số hiệu sheet, STT)"),
    "hint2": (u"Tick 'same for all' in the purple row to give every sheet that value (the column locks). "
              u"Lọc lists offer the values already used in the model; you can also type a new one. "
              u"⧉ on a row = same callout on other levels: each level you pick gets a row (⊕) with a new callout "
              u"on that level's floor plan, its views and its own sheet.",
              u"Tích 'giống nhau' ở dòng tím để mọi sheet dùng cùng giá trị (cột bị khóa). "
              u"Danh sách Lọc có sẵn các giá trị đã dùng trong mô hình; bạn cũng có thể gõ giá trị mới. "
              u"⧉ trên một dòng = cùng callout ở tầng khác: mỗi tầng bạn chọn được thêm một dòng (⊕) với callout mới "
              u"trên mặt bằng của tầng đó, các view và sheet riêng."),
    "btn_create": (u"Create %d sheet%s", u"Tạo %d sheet%s"),
    "btn_cancel": (u"Cancel", u"Hủy"),
    "tip_levels": (u"Same callout on other levels: adds a row (and a sheet) per level",
                   u"Cùng callout ở tầng khác: thêm một dòng (và một sheet) cho mỗi tầng"),
    "tip_remove": (u"Remove this row", u"Xóa dòng này"),
    "level_on": (u"⊕ %s  on", u"⊕ %s  trên"),
    "tip_host": (u"New callout, same area as '%s', made on this floor plan of %s",
                 u"Callout mới, cùng vùng với '%s', đặt trên mặt bằng này của %s"),
    "callout_on": (u"%s   (on %s)", u"%s   (trên %s)"),
    # ---------------- window messages ----------------
    "st_dup": (u"Sheet number %s is used in more than one row.", u"Số hiệu sheet %s bị trùng ở nhiều dòng."),
    "st_exists": (u"Sheet %s already exists.", u"Sheet %s đã có trong mô hình."),
    "st_keep_one": (u"Keep at least one sheet row.", u"Cần giữ ít nhất một dòng sheet."),
    "st_no_active": (u"No (more) callouts on the active view '%s'.", u"Không còn callout nào trên view đang mở '%s'."),
    "st_number_first": (u"Type a sheet number ending in digits in row 1 first (e.g. A.CD.2301).",
                        u"Hãy gõ số hiệu sheet có số ở cuối ở dòng 1 trước (vd. A.CD.2301)."),
    "st_pick_first": (u"Pick a callout in that row first, then click ⧉.",
                      u"Hãy chọn callout ở dòng đó trước, rồi bấm ⧉."),
    "st_no_levels": (u"No other level has a floor plan to hold the callout.",
                     u"Không có tầng nào khác có mặt bằng để đặt callout."),
    "pick_label": (u"%s      → new callout on plan: %s", u"%s      → callout mới trên mặt bằng: %s"),
    "pick_title": (u"Same callout on other levels: %s", u"Cùng callout ở tầng khác: %s"),
    "pick_missing": (u"   (no floor plan, not listed: %d levels)", u"   (không có mặt bằng, không liệt kê: %d tầng)"),
    "pick_button": (u"Add a sheet for each", u"Thêm sheet cho mỗi tầng"),
    "st_already": (u"Already in the table, not added again: %s", u"Đã có trong bảng, không thêm lại: %s"),
    "st_no_callouts": (u"There are no callouts in this model.", u"Mô hình không có callout nào."),
    "v_scale": (u"Scale must be a whole number, e.g. 50.", u"Tỉ lệ phải là số nguyên, vd. 50."),
    "v_host": (u"Row %d: pick the floor plan for the new callout.", u"Dòng %d: chọn mặt bằng cho callout mới."),
    "v_callout": (u"Row %d: pick a callout.", u"Dòng %d: chọn callout."),
    "v_number": (u"Row %d: type a sheet number.", u"Dòng %d: gõ số hiệu sheet."),
    "v_number_dup": (u"Row %d: sheet number %s is in more than one row.", u"Dòng %d: số hiệu sheet %s bị trùng."),
    "v_number_exists": (u"Row %d: sheet %s already exists.", u"Dòng %d: sheet %s đã có."),
    "v_name": (u"Row %d: type a sheet name.", u"Dòng %d: gõ tên sheet."),
    "v_sfx": (u"Every view in section 1 needs a name.", u"Mỗi view ở mục 1 cần có tên."),
    "v_sfx_dup": (u"View names in section 1 must be different.", u"Tên các view ở mục 1 phải khác nhau."),
    "v_tb": (u"Pick a title block.", u"Chọn khung tên."),
    "v_pattern": (u"Line pattern '%s' not found.", u"Không có kiểu nét '%s'."),
    "est": (u"%d sheet%s, %d views, about %s.   Free memory: %s.",
            u"%d sheet%s, %d view, khoảng %s.   Bộ nhớ trống: %s."),
    "sec": (u"%d s", u"%d giây"),
    "min": (u"%d min", u"%d phút"),
    # ---------------- risk (core.batch_risk) ----------------
    "r_tested": (u"%d sheets / %d views is more than the largest batch tested (%d sheets / %d views). "
                 u"Split it into smaller batches.",
                 u"%d sheet / %d view vượt quá lô lớn nhất đã thử (%d sheet / %d view). "
                 u"Hãy chia thành các lô nhỏ hơn."),
    "r_long": (u"Long run: Revit will be busy for about %d min. Don't close Revit while it works.",
               u"Chạy lâu: Revit sẽ bận khoảng %d phút. Đừng tắt Revit trong lúc chạy."),
    "r_mem_high": (u"Only %.1f GB of memory is free on this PC. Close other programs or models first, "
                   u"or make fewer sheets.",
                   u"Máy chỉ còn %.1f GB bộ nhớ trống. Hãy đóng bớt chương trình hoặc mô hình khác, "
                   u"hoặc tạo ít sheet hơn."),
    "r_mem_warn": (u"Only %.1f GB of memory is free on this PC. Opening many new sheets afterwards may "
                   u"make Revit slow or unstable; save your work first.",
                   u"Máy chỉ còn %.1f GB bộ nhớ trống. Mở nhiều sheet mới sau đó có thể làm Revit "
                   u"chậm hoặc không ổn định; hãy lưu bài trước."),
    # ---------------- run ----------------
    "risk_high": (u"⚠ This batch may be too big for Revit.", u"⚠ Lô này có thể quá lớn với Revit."),
    "risk_warn": (u"Heads-up before you start.", u"Lưu ý trước khi chạy."),
    "continue": (u"Continue anyway?", u"Vẫn tiếp tục?"),
    "progress": (u"Dàn trang hoàn thiện: sheet {value} of {max_value}   (Cancel = undo everything)",
                 u"Dàn trang hoàn thiện: sheet {value} / {max_value}   (Hủy = hoàn tác tất cả)"),
    "cancelled": (u"Cancelled by you after %d of %d sheets.", u"Bạn đã hủy sau %d / %d sheet."),
    "mem_stop": (u"Stopped for safety after %d of %d sheets: free memory fell to %.1f GB. "
                 u"Close other programs or make fewer sheets.",
                 u"Dừng để an toàn sau %d / %d sheet: bộ nhớ trống còn %.1f GB. "
                 u"Hãy đóng bớt chương trình hoặc tạo ít sheet hơn."),
    "row_err": (u"Row %d (sheet %s): %s", u"Dòng %d (sheet %s): %s"),
    "nothing": (u"Nothing was changed.", u"Không có gì bị thay đổi."),
    "no_sheet": (u"No sheet was made.", u"Không tạo được sheet nào."),
    "win_fail": (u"The window couldn't open; nothing was changed.", u"Không mở được cửa sổ; không có gì bị thay đổi."),
    "done": (u"Made %d sheet%s with %d views.\nDetails are in the pyRevit output window. Ctrl+Z undoes it all.",
             u"Đã tạo %d sheet%s với %d view.\nChi tiết trong cửa sổ output của pyRevit. Ctrl+Z để hoàn tác tất cả."),
    "check": (u"Please check:", u"Cần kiểm tra:"),
    "more": (u"… and %d more in the output window.", u"… và %d mục khác trong cửa sổ output."),
    "md_head": (u"| View | Template | Scale |\n|---|---|---|", u"| View | Template | Tỉ lệ |\n|---|---|---|"),
    "md_notes": (u"**Notes**", u"**Ghi chú**"),
    # ---------------- core notes / errors ----------------
    "n_name_used": (u"Name '%s' already used, used '%s'.", u"Tên '%s' đã có, dùng '%s'."),
    "e_count": (u"count = %d but the recipe has only %d rows.", u"count = %d nhưng danh sách chỉ có %d dòng."),
    "e_recipe": (u"Recipe is empty: give a list of [suffix, view template name, kind].",
                 u"Danh sách view trống: cần [tên, view template, loại]."),
    "n_no_rcp": (u"no ceiling plan found for level %s", u"không có mặt bằng trần cho tầng %s"),
    "n_rcp_made": (u"Ceiling view made as a new callout on '%s' (tags/dimensions not copied).",
                   u"View trần được tạo bằng callout mới trên '%s' (không chép tag/kích thước)."),
    "n_dont_fit": (u"Views don't fit on one sheet: grid %d x %d mm vs drawing area %d x %d mm. "
                   u"Use a smaller scale or crop.",
                   u"Các view không vừa một sheet: lưới %d x %d mm so với vùng vẽ %d x %d mm. "
                   u"Hãy dùng tỉ lệ nhỏ hơn hoặc thu nhỏ vùng crop."),
    "n_side": (u"Side bubbles/heads reach %d mm outside the crops; only %d mm + gap fits, "
               u"so side-by-side views may touch until your template hides them.",
               u"Đầu trục/ký hiệu hai bên vượt %d mm ra ngoài crop; chỉ có chỗ %d mm + khoảng hở, "
               u"nên các view cạnh nhau có thể chạm nhau cho đến khi template ẩn chúng."),
    "n_topbottom": (u"Top/bottom bubbles/heads reach %d mm outside the crops; only %d mm + gap fits, "
                    u"so stacked views may touch until your template hides them.",
                    u"Đầu trục/ký hiệu trên-dưới vượt %d mm ra ngoài crop; chỉ có chỗ %d mm + khoảng hở, "
                    u"nên các view chồng nhau có thể chạm nhau cho đến khi template ẩn chúng."),
    "n_layout": (u"Layout: %d column(s) x %d row(s), room around each crop %d mm (sides) / %d mm (top-bottom).",
                 u"Bố cục: %d cột x %d hàng, khoảng trống quanh crop %d mm (hai bên) / %d mm (trên-dưới)."),
    "e_copy_nf": (u"Callout id %s (to copy) not found.", u"Không tìm thấy callout id %s (để sao chép)."),
    "e_host": (u"Pick the floor plan that will hold the new callout.", u"Chọn mặt bằng sẽ chứa callout mới."),
    "e_owned": (u"Plan '%s' is being edited by %s (worksharing). Ask them to sync / relinquish, or pick another plan.",
                u"Mặt bằng '%s' đang được %s chỉnh sửa (worksharing). Nhờ họ đồng bộ / trả quyền, hoặc chọn mặt bằng khác."),
    "e_callout_id": (u"Callout id %s not found.", u"Không tìm thấy callout id %s."),
    "e_callout_name": (u"Callout not found: %s", u"Không tìm thấy callout: %s"),
    "e_select": (u"Select the callout, open it, or give its name.", u"Hãy chọn callout, mở nó, hoặc nhập tên."),
    "e_sheet_number": (u"Give a sheet number for the new sheet.", u"Cần số hiệu cho sheet mới."),
    "e_tpl": (u"View templates not found: %s", u"Không tìm thấy view template: %s"),
    "e_tb": (u"Title block not found: %s", u"Không tìm thấy khung tên: %s"),
    "n_vp_type": (u"Viewport type '%s' not found, kept the default.", u"Không có kiểu viewport '%s', giữ mặc định."),
    "e_sheet_exists": (u"Sheet %s already exists. Give a new sheet number.", u"Sheet %s đã có. Hãy dùng số hiệu mới."),
    "n_new_callout": (u"New callout '%s' made on plan '%s' (same area as '%s'; its tags/dimensions are not copied).",
                      u"Đã tạo callout mới '%s' trên mặt bằng '%s' (cùng vùng với '%s'; không chép tag/kích thước)."),
    "n_skipped": (u"Skipped '%s': %s.", u"Bỏ qua '%s': %s."),
    "n_cant_dup": (u"this callout can't be duplicated that way", u"callout này không nhân bản được theo cách đó"),
    "n_tpl_bad": (u"'%s': template '%s' doesn't fit this view type, view kept without template.",
                  u"'%s': template '%s' không hợp loại view này, view giữ không có template."),
    "e_no_views": (u"No views were made (see notes): %s", u"Không tạo được view nào (xem ghi chú): %s"),
    "n_auto_tpl": (u"'%s': Revit gave it the default template '%s'; removed because you chose no template.",
                   u"'%s': Revit tự gán template mặc định '%s'; đã bỏ vì bạn chọn không dùng template."),
    "n_scale_tpl": (u"'%s': scale 1:%d comes from template '%s' (not 1:%d).",
                    u"'%s': tỉ lệ 1:%d lấy theo template '%s' (không phải 1:%d)."),
    "n_param_nf": (u"Sheet parameter '%s' not found, not set.", u"Không có tham số sheet '%s', không điền."),
    "n_param_ro": (u"Sheet parameter '%s' is read-only, not set.", u"Tham số sheet '%s' chỉ đọc, không điền."),
    "n_param_bad": (u"Sheet parameter '%s' couldn't take '%s'.", u"Tham số sheet '%s' không nhận giá trị '%s'."),
    "n_cant_place": (u"'%s' can't be placed on a sheet (already placed?).", u"'%s' không đặt được lên sheet (đã đặt rồi?)."),
    "n_revit_warn": (u"Revit warning (not shown as a pop-up): %s", u"Cảnh báo của Revit (không hiện hộp thoại): %s"),
    "n_pattern_nf": (u"Line pattern '%s' not found; crop borders left as they were.",
                     u"Không có kiểu nét '%s'; viền crop giữ nguyên."),
    "n_crop_fail": (u"'%s': crop border pattern couldn't be set.", u"'%s': không đổi được kiểu nét viền crop."),
    "n_area_default": (u"Drawing area of title block '%s' not found; the FPT P5 A1 area was used. Cần xác nhận lại",
                       u"Không đọc được vùng vẽ của khung tên '%s'; đã dùng vùng của khung FPT P5 A1. Cần xác nhận lại"),
}


def T(lang, key, *args):
    """Text for `key` in `lang` ('en' / 'vi'), filled with % args."""
    pair = TEXT.get(key)
    if pair is None:
        return key
    s = pair[1] if lang == "vi" else pair[0]
    return s % args if args else s


def plural(lang, n):
    """English plural 's' (Vietnamese has none)."""
    return u"" if lang == "vi" or n == 1 else u"s"


def check_texts():
    """Both languages of every text take the same number of % fill-ins (used by tests)."""
    bad = []
    for k, (en, vi) in TEXT.items():
        if en.count(u"%") != vi.count(u"%"):
            bad.append(k)
    return bad
