# -*- coding: utf-8 -*-
"""
Dàn trang tự động - four-step window (What -> Preset -> Room finishes -> Create)
===============================================================================
Sketch OK'd by the user 2026-11-06 (chat mockup): 1 kind / callout / levels / views, 2 preset + check
against the model (offer the templates of the user's own sheets of the same kind) + title block ticks
(all off until picked, user 2026-11-06) + author, 3 room finishes (numbered map, tick + type + height,
height capped at the storey), 4 summary + time estimate + Create. Built to references/03_tool-ui-direction.md:
step bar, chips, live panel on the right, one blue main button, EN | VI remembered, Arial, every WPF handler
wrapped (`safe`), no loop variable reuses a window part, no DoubleCollection([..]).

READ-ONLY window (scans use the tools' own rolled-back searches). After ShowDialog: .choice = "create" and
.plan (input of av_dan_trang_tu_dong.run_chain) | None. .remember = settings to keep. IronPython 2.7.
"""
from System.Windows import (Window, Thickness, WindowStartupLocation, ResizeMode, VerticalAlignment,
                            TextWrapping, FontWeights, CornerRadius, HorizontalAlignment)
from System.Windows.Controls import (TextBlock, StackPanel, Orientation, Button, TextBox, ScrollViewer,
                                     ScrollBarVisibility, DockPanel, Dock, Border, CheckBox, ComboBox,
                                     Canvas, WrapPanel)
from System.Windows.Shapes import Polygon, Rectangle
from System.Windows.Media import SolidColorBrush, Color, Brushes, FontFamily, PointCollection
from System.Windows.Input import Cursors
from System.Windows.Controls import TextChangedEventHandler
from System.Windows import Point

import av_dan_trang_tu_dong as DT

LAST_ERROR = []
MAP_W = 330.0
MAP_H = 230.0

TXT = {
    "en": {"title": u"Dàn trang tự động v3","s1": u"1 Start", "s2": u"2 Where", "s3": u"3 Sheet",
           "s4": u"4 Room finishes", "s5": u"5 Preview", "kind": u"Kind",
           "m_preset": u"Preset", "m_custom": u"Custom",
           "m_preset_tip": u"Many levels: the callout tool finds the lifts / stairs on every level you pick.",
           "m_custom_tip": u"One level (the open plan): pick a callout or draw your own rectangle.",
           "find_lv": u"Find on these levels", "find_lv_tip": u"Callout tool, read only. A core whose layout "
           u"changes between levels is split into groups: one set of sheets per group.",
           "grp_none": u"Not searched yet: pick the levels, then click Find.",
           "grp_reuse": u"existing callout '%s'", "grp_new": u"new callout", "grp_n": u"%d level(s)",
           "draw": u"Draw rectangle…", "draw_tip": u"The window hides; drag a rectangle in the open plan.",
           "pick_co": u"Callout on this level", "open_plan": u"Open plan: %s",
           "no_plan": u"Open a floor plan first (Custom works on the open plan's level).",
           "drawn": u"Drawn: %s", "e_groups": u"Find, then tick at least one.",
           "later_jobs": u"%s: sheets are worked out when its callout is made (numbers follow the ones before).",
           "room_rf": u"Each room's own unfinished rooms get the model's most used finish type and height. "
           u"Type a value below only if the model has none (e.g. no ceiling built yet).",
           "room_h": u"mm (ceiling height / floor offset)",
           "room": u"Phòng kỹ thuật", "room_lv": u"%s: %d room(s), one row each; sheets filled biggest room first, "
           u"(1/2), (2/2) when they don't fit one", "room_tip": u"Rooms are found by the Callout tool's "
           u"technical-room names; one level per sheet",
           "sum_groups": u"%d callout group(s)",
           "lg_out": u"(leave this legend out)",
           "no_legend": u"This model has no legend view, and Revit can't make the first one: no keyplan and no "
           u"material legend can be made. Make one empty legend first (View → Legends → Legend), then come back.",
           "tpl_ask": u"No view template for %s in the preset: choose one", "tpl_choose": u"— choose —",
           "e_tpl": u"Choose a view template for: %s",
           "c_note": u"No preset: these settings are kept for the next Custom run.", "lift": u"Thang máy", "stair": u"Thang bộ", "apt": u"Căn hộ",
           "which": u"Which", "new_co": u"+ New callout on a plan…", "parent": u"Plan", "find": u"Find cores",
           "found": u"Found", "on_sheets": u"already on %s", "levels": u"Levels from", "to": u"to",
           "views": u"Views", "preset": u"Preset", "no_preset": u"(no preset: tool defaults)",
           "check": u"Check against this model", "use_offer": u"Use the ones of my sheets %s",
           "offer_none": u"No sheet of this kind in the model to copy from.",
           "kp": u"Keyplan", "kp_keep": u"as the preset", "kp_none": u"no keyplan", "kp_new": u"make new: ",
           "kp_link": u"from", "host": u"(this model)", "numbers": u"First sheet number",
           "tb": u"Title block", "tb_ticks": u"Ticks (all off until you pick)", "author": u"Author / drawn by",
           "author_tip": u"Text parameter of the title block (or sheet) to fill on the new sheets; empty = left as is.",
           "jobs": u"Sheets", "rf": u"Build finishes (no labels)", "ceil": u"Ceilings", "floor": u"Floors",
           "scan": u"Find spaces", "scan_tip": u"Searches rooms + spaces without a Room on the existing callouts "
           u"(rolled back). About 30 s per level.", "type": u"type", "height": u"mm",
           "not_scanned": u"Not searched yet: click Find spaces.",
           "later": u"%s: no callout yet; its rooms are matched at Create by position (Cần xác nhận lại).",
           "rf_skip": u"Already-built finishes are skipped at Create.",
           "annot": u"Auto annotate (dims, tags, material legend)", "tidy": u"Sắp xếp trang (last)",
           "tidy_ask": u"Ask me about sheets that don't fit",
           "tidy_ask_tip": u"Off: a sheet that doesn't fit is left as it is. On: you get a suggestion (which views to "
                           u"move off, and where) and pick Move and arrange both / Arrange anyway / Skip.",
           "qa": u"QA check", "qa_tip": u"Runs under CPython only (06_qa-check): run it from Claude for now.",
           "est": u"About %d min of Revit work (first run's speeds, Cần xác nhận lại).",
           "undo": u"One Ctrl+Z per step (callout, keyplan, sheets, finishes, annotate, tidy).",
           "back": u"Back", "next": u"Next", "cancel": u"Cancel", "create": u"Create",
           "e_callout": u"Pick a callout (or a new one).", "e_levels": u"Pick the levels.",
           "e_views": u"Tick at least one view.", "e_bad": u"Fix the red items of the check first.",
           "e_jobs": u"%s", "e_num": u"Type the first sheet number.", "e_pick": u"Find the cores, then pick one.",
           "e_kpname": u"Type the new keyplan's name.", "e_h": u"Heights must be numbers (mm).",
           "error": u"Error: %s", "jobs_n": u"%d sheet(s) · %d view(s)", "busy": u"Working…",
           "sum_co": u"Callout: %s", "sum_new": u"New callout: %s on %s", "sum_kp": u"New keyplan: %s",
           "sum_rf": u"Finishes to build: %d", "names": u"Numbers and names", "too_big": u"Bigger than the callout: not this core's room (not ticked).", "iso": u"ISO numbers",
           "iso_tip": u"Numbers <stage>.<folder>.<next free> and the two filter parameters from the preset (company "
           u"naming). Off = your own numbers from the first one.", "code": u"Code in the name",
           "per_sheet": u"Levels per sheet", "auto": u"Auto", "more": u"… %d more · show", "cell_fit": u"levels per sheet: auto",
           "fit_ok": u"fits · margin %g mm", "fit_short": u"%d mm short · margin %g mm",
           "fit_off": u"no annotation margin",
           "paper_used": u"paper used %d%%",
           "paper_low": u"The plans cover only %d%% of the paper at 1/%d; 1/%d still fits",
           "paper_after": u"(about %d%%)",
           "paper_tpl": u"Copy templates at the sheet's scale will be ticked (a template locks its own scale).",
           "paper_use": u"Use 1/%d",
           "paper_tip": u"Sets the sheet scale and works the sheets out again; nothing is made until Create. "
                        u"Check it is a scale your standard allows."},
    "vi": {"title": u"Dàn trang tự động v3","s1": u"1 Bắt đầu", "s2": u"2 Ở đâu", "s3": u"3 Sheet",
           "s4": u"4 Hoàn thiện phòng", "s5": u"5 Xem trước", "kind": u"Loại",
           "m_preset": u"Preset", "m_custom": u"Tuỳ chỉnh",
           "m_preset_tip": u"Nhiều tầng: công cụ callout tự tìm thang máy / thang bộ trên mọi tầng bạn chọn.",
           "m_custom_tip": u"Một tầng (mặt bằng đang mở): chọn callout hoặc tự vẽ hình chữ nhật.",
           "find_lv": u"Tìm trên các tầng này", "find_lv_tip": u"Công cụ callout, chỉ đọc. Lõi có bố cục thay "
           u"đổi giữa các tầng được tách nhóm: mỗi nhóm một bộ sheet.",
           "grp_none": u"Chưa tìm: chọn tầng rồi bấm Tìm.",
           "grp_reuse": u"callout có sẵn '%s'", "grp_new": u"callout mới", "grp_n": u"%d tầng",
           "draw": u"Vẽ hình chữ nhật…", "draw_tip": u"Cửa sổ ẩn đi; kéo một hình chữ nhật trên mặt bằng đang mở.",
           "pick_co": u"Callout trên tầng này", "open_plan": u"Mặt bằng đang mở: %s",
           "no_plan": u"Hãy mở một mặt bằng trước (Tuỳ chỉnh làm trên tầng của mặt bằng đang mở).",
           "drawn": u"Đã vẽ: %s", "e_groups": u"Bấm Tìm rồi chọn ít nhất một.",
           "later_jobs": u"%s: sheet được tính khi callout được tạo (số tiếp theo các số trước).",
           "room_rf": u"Các phòng chưa hoàn thiện trong từng callout lấy loại và chiều cao dùng nhiều nhất trong "
           u"model. Chỉ nhập dưới đây khi model chưa có giá trị (vd. chưa có trần nào).",
           "room_h": u"mm (cao độ trần / cao độ sàn)",
           "room": u"Phòng kỹ thuật", "room_lv": u"%s: %d phòng, mỗi phòng một hàng; xếp phòng lớn trước, "
           u"(1/2), (2/2) khi một sheet không đủ", "room_tip": u"Phòng được tìm theo tên phòng kỹ thuật của "
           u"công cụ Callout; mỗi tầng một sheet",
           "sum_groups": u"%d nhóm callout",
           "lg_out": u"(bỏ legend này)",
           "no_legend": u"Model chưa có legend view nào, và Revit không tạo được legend đầu tiên: không làm được "
           u"keyplan và bảng vật liệu. Hãy tạo một legend trống trước (View → Legends → Legend), rồi quay lại.",
           "tpl_ask": u"Preset chưa có view template cho %s: hãy chọn", "tpl_choose": u"— chọn —",
           "e_tpl": u"Hãy chọn view template cho: %s",
           "c_note": u"Không dùng preset: các thiết lập này được giữ cho lần Tuỳ chỉnh sau.", "lift": u"Thang máy", "stair": u"Thang bộ", "apt": u"Căn hộ",
           "which": u"Cái nào", "new_co": u"+ Callout mới trên mặt bằng…", "parent": u"Mặt bằng",
           "find": u"Tìm lõi", "found": u"Tìm được", "on_sheets": u"đã có trên %s", "levels": u"Tầng từ",
           "to": u"đến", "views": u"View", "preset": u"Preset", "no_preset": u"(không có preset: mặc định)",
           "check": u"Kiểm tra với model này", "use_offer": u"Dùng theo sheet của tôi %s",
           "offer_none": u"Model chưa có sheet loại này để lấy theo.",
           "kp": u"Keyplan", "kp_keep": u"theo preset", "kp_none": u"không keyplan", "kp_new": u"tạo mới: ",
           "kp_link": u"từ", "host": u"(model này)", "numbers": u"Số sheet đầu tiên",
           "tb": u"Khung tên", "tb_ticks": u"Ô tick (tắt hết đến khi chọn)", "author": u"Người vẽ",
           "author_tip": u"Tham số chữ của khung tên (hoặc sheet) điền vào các sheet mới; trống = giữ nguyên.",
           "jobs": u"Sheet", "rf": u"Dựng hoàn thiện (không ghi chú)", "ceil": u"Trần", "floor": u"Sàn",
           "scan": u"Tìm phòng", "scan_tip": u"Tìm phòng + không gian chưa có Room trên các callout đã có "
           u"(hoàn tác ngay). Khoảng 30 s mỗi tầng.", "type": u"loại", "height": u"mm",
           "not_scanned": u"Chưa tìm: bấm Tìm phòng.",
           "later": u"%s: chưa có callout; phòng được khớp theo vị trí khi Tạo (Cần xác nhận lại).",
           "rf_skip": u"Hoàn thiện đã có sẽ được bỏ qua khi Tạo.",
           "annot": u"Auto annotate (kích thước, tag, chú thích vật liệu)", "tidy": u"Sắp xếp trang (cuối)",
           "tidy_ask": u"Hỏi tôi khi sheet không vừa",
           "tidy_ask_tip": u"Tắt: sheet không vừa được giữ nguyên. Bật: có gợi ý (chuyển view nào, sang đâu) và bạn "
                           u"chọn Chuyển view và sắp xếp cả hai / Vẫn sắp xếp / Bỏ qua.",
           "qa": u"Kiểm tra QA", "qa_tip": u"Chỉ chạy được bằng CPython (06_qa-check): tạm chạy qua Claude.",
           "est": u"Khoảng %d phút Revit làm việc (tốc độ lần chạy đầu, Cần xác nhận lại).",
           "undo": u"Mỗi bước một lần Ctrl+Z (callout, keyplan, sheet, hoàn thiện, ghi chú, sắp xếp).",
           "back": u"Quay lại", "next": u"Tiếp", "cancel": u"Huỷ", "create": u"Tạo",
           "e_callout": u"Chọn một callout (hoặc callout mới).", "e_levels": u"Chọn tầng.",
           "e_views": u"Chọn ít nhất một view.", "e_bad": u"Sửa các mục đỏ của phần kiểm tra trước.",
           "e_jobs": u"%s", "e_num": u"Nhập số sheet đầu tiên.", "e_pick": u"Bấm Tìm lõi rồi chọn một.",
           "e_kpname": u"Nhập tên keyplan mới.", "e_h": u"Cao độ phải là số (mm).",
           "error": u"Lỗi: %s", "jobs_n": u"%d sheet · %d view", "busy": u"Đang xử lý…",
           "sum_co": u"Callout: %s", "sum_new": u"Callout mới: %s trên %s", "sum_kp": u"Keyplan mới: %s",
           "sum_rf": u"Hoàn thiện sẽ dựng: %d", "names": u"Số và tên sheet", "too_big": u"Lớn hơn callout: không phải phòng của lõi này (không chọn).", "iso": u"Số theo ISO",
           "iso_tip": u"Số <giai đoạn>.<thư mục>.<số trống kế> và hai tham số lọc theo preset (quy định công ty). "
           u"Tắt = số của bạn, bắt đầu từ số đầu tiên.", "code": u"Mã trong tên",
           "per_sheet": u"Số tầng mỗi sheet", "auto": u"Tự động", "more": u"… thêm %d · hiện", "cell_fit": u"số tầng mỗi sheet: tự động",
           "fit_ok": u"vừa · lề %g mm", "fit_short": u"thiếu %d mm · lề %g mm",
           "fit_off": u"chưa có lề ghi chú",
           "paper_used": u"giấy dùng %d%%",
           "paper_low": u"Bản vẽ chỉ chiếm %d%% giấy ở 1/%d; 1/%d vẫn vừa",
           "paper_after": u"(khoảng %d%%)",
           "paper_tpl": u"Sẽ tick 'Sao chép template theo tỉ lệ sheet' (có template khóa tỉ lệ riêng).",
           "paper_use": u"Dùng 1/%d",
           "paper_tip": u"Đổi tỉ lệ sheet và tính lại các sheet; chưa tạo gì cho đến khi bấm Tạo. "
                        u"Kiểm tra tỉ lệ có đúng tiêu chuẩn không."},
}
# v3 (user 2026-11-16 "rebuild, improve anything possible"): the window follows the agreed sketches
# (dan_trang_custom / preset / advanced_tab sketches, 2026-11-11): 1 Start -> 2 Settings (Settings | Advanced)
# -> 3 Preview -> Create. Texts of the new parts:
TXT3 = {
    "en": {"s1": u"1 Start", "s2": u"2 Settings", "s3": u"3 Preview", "s4": u"4 Run",
           "tab_set": u"Settings", "tab_adv": u"Advanced",
           "loc": u"1 · Location (level: %s, the open plan)", "where": u"1 · What and where",
           "sel_co": u"Select callout", "draw_own": u"Draw my own", "pick_view": u"Pick in view",
           "pick_tip": u"The window hides; click a callout's boundary in the open plan.",
           "plans": u"2 · Plans on the sheet", "col_kind": u"Kind", "col_tpl": u"View template",
           "col_scale": u"Scale",
           "tpl_copy": u"Copy templates at the sheet's scale",
           "tpl_copy_tip": u"A template that fixes another scale (e.g. 1/150) gets a copy at the sheet's scale, "
                           u"named '… 1/100', reused next time. Your template is never changed.",
           "scale_warn": u"the template fixes 1/%d, not the sheet's 1/%d: tick 'Copy templates…' to keep 1/%d",
           "kp_premade": u"  (your legend, no mark)",
           "tags_missing": u"No %s tag family is loaded in this model: those finishes won't be tagged. Load the tag "
                           u"family (e.g. from P5) before Create.",
           "tag_floor": u"floor", "tag_ceiling": u"ceiling",
           "trim_grids": u"Trim grids to the border",
           "trim_grids_tip": u"Each plan's grids end 15 mm on paper past its border, bubbles there; in that plan only, "
                             u"the main plans keep the full grids (Dàn trang hoàn thiện).",
           "kp_by_level": u"Each sheet: its level's keyplan",
           "kp_by_level_tip": u"A sheet gets the keyplan made for its own level when there is one (several levels: "
                              u"the lowest); else the keyplan above.",
           "sheet": u"3 · Sheet", "sheet_no": u"Sheet number", "sheet_name": u"Sheet name",
           "legends": u"Legends", "margin": u"Margin (mm)", "scale": u"Sheet scale",
           "margin_tip": u"Room kept round each plan for its dims and tags (your P5 sheets: about 42 mm). "
                         u"Empty = the views are fitted bare and may overflow once annotated.",
           "steps_after": u"4 · Steps after the sheet", "st_rf": u"Room finishes", "st_annot": u"Dims + tags",
           "st_legend": u"Material legend", "st_tidy": u"Sắp xếp trang",
           "changed": u"%d changed from the preset", "upd": u"Update preset", "save_new": u"Save as new",
           "save_as": u"Save as preset", "rename": u"Rename", "delete": u"Delete",
           "sure_del": u"Delete preset '%s'? Click Delete again to confirm.",
           "sure_upd": u"Overwrite preset '%s' with these settings? Click Update again to confirm.",
           "name_new": u"New preset name:", "ok": u"OK", "saved": u"Saved preset: %s", "deleted": u"Deleted preset: %s",
           "renamed": u"Renamed to: %s", "e_name": u"Type a name that isn't used yet.",
           "missing": u"Not in this model: pick one of its own (this run only)",
           "no_lg": u"(no legends in this model)", "n_sel": u"%d selected", "pick_lg": u"Pick legends",
           "adv_plans": u"Plans on the sheet", "adv_sheet": u"Sheet", "adv_naming": u"Naming",
           "vt": u"View type", "ann": u"Annotate (Auto annotate items for this plan)",
           "name_pat": u"View name", "name_ex": u"Example: %s",
           "name_tip": u"Blocks: {kind} = the plan (TƯỜNG, SÀN…), {callout} = the callout's name, {level} = its level. "
                       u"Empty = the tool's own '<callout> - <kind>'.",
           "rf_box": u"Room finishes (%d to build)", "show": u"show", "hide": u"hide",
           "start_check": u"Setup check: %d item(s) of this preset are not in this model; pick them on Settings.",
           "start_ok": u"Setup check: everything this preset needs is in this model.",
           "run_note": u"Create runs: callouts → keyplan → sheets → room finishes → dims + tags → material legend "
                       u"→ Sắp xếp trang. One Ctrl+Z per step.",
           "i_outer": u"Dims: overall", "i_grids": u"Dims: grids", "i_rooms": u"Dims: rooms",
           "i_open": u"Dims: wall openings", "i_doors": u"Dims: doors", "i_steps": u"Stepped rows",
           "i_ceil_edges": u"Dims: ceiling edges", "i_lights": u"Dims: lights", "i_t_doors": u"Door tags",
           "i_t_windows": u"Window tags", "i_t_walls": u"Wall tags", "i_t_ceilings": u"Ceiling tags",
           "i_t_floors": u"Floor finish tags", "i_t_spots": u"Spot levels", "i_t_skirting": u"Skirting",
           "i_t_legend": u"Material legend"},
    "vi": {"s1": u"1 Bắt đầu", "s2": u"2 Thiết lập", "s3": u"3 Xem trước", "s4": u"4 Chạy",
           "tab_set": u"Thiết lập", "tab_adv": u"Nâng cao",
           "loc": u"1 · Vị trí (tầng: %s, mặt bằng đang mở)", "where": u"1 · Cái gì và ở đâu",
           "sel_co": u"Chọn callout", "draw_own": u"Tự vẽ", "pick_view": u"Chọn trên bản vẽ",
           "pick_tip": u"Cửa sổ ẩn đi; bấm vào viền một callout trên mặt bằng đang mở.",
           "plans": u"2 · Mặt bằng trên sheet", "col_kind": u"Loại", "col_tpl": u"View template",
           "col_scale": u"Tỉ lệ",
           "tpl_copy": u"Sao template theo tỉ lệ sheet",
           "tpl_copy_tip": u"Template khoá tỉ lệ khác (vd. 1/150) được sao một bản theo tỉ lệ sheet, tên '… 1/100', "
                           u"dùng lại lần sau. Template gốc không bị đổi.",
           "scale_warn": u"template khoá 1/%d, không phải 1/%d của sheet: chọn 'Sao template…' để giữ 1/%d",
           "kp_premade": u"  (legend có sẵn, không đánh dấu)",
           "tags_missing": u"Model chưa có family tag %s: các lớp hoàn thiện đó sẽ không được tag. Hãy load family "
                           u"tag (vd. từ P5) trước khi bấm Tạo.",
           "tag_floor": u"sàn", "tag_ceiling": u"trần",
           "trim_grids": u"Cắt lưới trục theo khung",
           "trim_grids_tip": u"Lưới trục của mỗi mặt bằng dừng 15 mm (trên giấy) ngoài khung, đầu trục ở đó; chỉ trong "
                             u"mặt bằng đó, mặt bằng chính giữ nguyên (Dàn trang hoàn thiện).",
           "kp_by_level": u"Mỗi sheet: keyplan của tầng đó",
           "kp_by_level_tip": u"Sheet lấy keyplan làm cho tầng của nó nếu có (nhiều tầng: tầng thấp nhất); "
                              u"không có thì dùng keyplan ở trên.",
           "sheet": u"3 · Sheet", "sheet_no": u"Số sheet", "sheet_name": u"Tên sheet",
           "legends": u"Legend", "margin": u"Lề (mm)", "scale": u"Tỉ lệ sheet",
           "margin_tip": u"Khoảng chừa quanh mỗi mặt bằng cho kích thước và tag (sheet P5 của bạn: khoảng 42 mm). "
                         u"Trống = xếp theo view trần, có thể tràn khi thêm ghi chú.",
           "steps_after": u"4 · Các bước sau sheet", "st_rf": u"Hoàn thiện phòng", "st_annot": u"Kích thước + tag",
           "st_legend": u"Bảng vật liệu", "st_tidy": u"Sắp xếp trang",
           "changed": u"%d thay đổi so với preset", "upd": u"Cập nhật preset", "save_new": u"Lưu preset mới",
           "save_as": u"Lưu thành preset", "rename": u"Đổi tên", "delete": u"Xoá",
           "sure_del": u"Xoá preset '%s'? Bấm Xoá lần nữa để chắc chắn.",
           "sure_upd": u"Ghi đè preset '%s' bằng thiết lập này? Bấm Cập nhật lần nữa để chắc chắn.",
           "name_new": u"Tên preset mới:", "ok": u"OK", "saved": u"Đã lưu preset: %s", "deleted": u"Đã xoá preset: %s",
           "renamed": u"Đã đổi tên: %s", "e_name": u"Nhập một tên chưa dùng.",
           "missing": u"Model này không có: chọn cái của model (chỉ lần chạy này)",
           "no_lg": u"(model chưa có legend)", "n_sel": u"đã chọn %d", "pick_lg": u"Chọn legend",
           "adv_plans": u"Mặt bằng trên sheet", "adv_sheet": u"Sheet", "adv_naming": u"Đặt tên",
           "vt": u"Kiểu view", "ann": u"Ghi chú (các mục Auto annotate cho mặt bằng này)",
           "name_pat": u"Tên view", "name_ex": u"Ví dụ: %s",
           "name_tip": u"Khối: {kind} = loại mặt bằng (TƯỜNG, SÀN…), {callout} = tên callout, {level} = tầng. "
                       u"Trống = tên mặc định '<callout> - <loại>'.",
           "rf_box": u"Hoàn thiện phòng (%d sẽ dựng)", "show": u"hiện", "hide": u"ẩn",
           "start_check": u"Kiểm tra: %d mục của preset không có trong model; chọn ở bước Thiết lập.",
           "start_ok": u"Kiểm tra: model có đủ mọi thứ preset cần.",
           "run_note": u"Tạo sẽ chạy: callout → keyplan → sheet → hoàn thiện phòng → kích thước + tag → bảng vật "
                       u"liệu → Sắp xếp trang. Mỗi bước một lần Ctrl+Z.",
           "i_outer": u"Kích thước: tổng", "i_grids": u"Kích thước: trục", "i_rooms": u"Kích thước: phòng",
           "i_open": u"Kích thước: lỗ tường", "i_doors": u"Kích thước: cửa", "i_steps": u"Hàng bậc",
           "i_ceil_edges": u"Kích thước: mép trần", "i_lights": u"Kích thước: đèn", "i_t_doors": u"Tag cửa đi",
           "i_t_windows": u"Tag cửa sổ", "i_t_walls": u"Tag tường", "i_t_ceilings": u"Tag trần",
           "i_t_floors": u"Tag hoàn thiện sàn", "i_t_spots": u"Cao độ", "i_t_skirting": u"Len chân tường",
           "i_t_legend": u"Bảng vật liệu"},
}
for _lg in ("en", "vi"):
    TXT[_lg].update(TXT3[_lg])
SCALES = [20, 25, 30, 50, 75, 100, 150, 200]

ROOM_PRESET = u"Phòng kỹ thuật"     # the preset Phòng kỹ thuật picks by default (made 2026-11-13 from A.CD.29.01)

CHECK_WORDS = {"titleblock": u"title block", "view_type": u"view type", "template": u"template",
               "template_scale": u"template scale", "keyplan": u"keyplan", "legend": u"legend",
               "template_auto": u"no template in the preset, using", "template_none": u"no template, everything shows"}


def _brush(r, g, b):
    return SolidColorBrush(Color.FromRgb(r, g, b))


BLUE = _brush(30, 110, 210)
GREY = _brush(120, 120, 120)
LINE = _brush(205, 210, 218)
LIGHT = _brush(235, 240, 247)
ORANGE = _brush(214, 120, 20)
RED = _brush(200, 40, 40)
GREEN = _brush(40, 140, 70)
ARIAL = FontFamily("Arial")
STATUS_BRUSH = {"ok": GREEN, "warn": ORANGE, "bad": RED}


def safe(fn):
    """Wrap a WPF handler: an uncaught error in a handler of a window Revit is showing closes Revit."""
    def wrapped(*args):
        try:
            return fn(*args)
        except Exception as err:
            import traceback
            LAST_ERROR.append(traceback.format_exc())
            try:
                args[0]._status(TXT[args[0].lang]["error"] % err, RED)
            except Exception:
                pass
    wrapped.__name__ = getattr(fn, "__name__", "handler")
    return wrapped


class AutoWindow(Window):
    # v2 (user 2026-11-11): plain attributes carried over when the window closes to let the user draw a
    # rectangle in Revit and is opened again (export_state / state=)
    STATE_KEYS = ("lang", "mode", "step", "done", "preset", "kind", "callout_id", "new_mode", "parent_id",
                  "items", "item_idx", "lv_from", "lv_to", "view_on", "offer_used", "kp_mode", "kp_name",
                  "kp_link", "first_number", "tb_ticks", "author_param", "author_value", "rf_on", "rf_mode",
                  "picks", "annot_on", "tidy_on", "tidy_ask", "groups", "group_on", "iso", "per_sheet", "code",
                  "gd", "tm", "c_tb", "c_rows", "tpl_pick", "room_h", "fix",
                  "tab", "adv_sel", "edit", "co_mode", "legend_on", "rf_open")

    def export_state(self):
        out = {}
        for k in self.STATE_KEYS:
            if hasattr(self, k):
                out[k] = getattr(self, k)
        return out

    def __init__(self, doc, uidoc, remembered, setup=None, scanner=None, jobber=None, state=None):
        self.doc = doc
        self.uidoc = uidoc
        self.rem = remembered
        self.lang = remembered("lang", "en") if remembered("lang", "en") in TXT else "en"
        self.choice = None
        self.plan = None
        self.remember = {}
        self.step = 1
        self.done = set()
        self._building = False
        self.scanner = scanner or (lambda view: DT.scan_view(self.doc, view, self.lang))
        self.jobber = jobber or (lambda cfg: DT.build_jobs(self.doc, cfg))
        # --- model setup (19_/01_read_setup)
        if setup is None:
            res, ns = DT.read_setup(doc, "")
            setup = (res, ns["kind_of"])
        self.setup, self.kind_of = setup
        self.levels = self.setup.get("levels") or []
        self.presets, cur = DT.presets()
        self.preset_names = sorted(self.presets.keys())
        want = remembered("preset", u"") or cur
        self.preset = want if want in self.presets else (self.preset_names[0] if self.preset_names else u"")
        self.kind = remembered("kind", "lift") if remembered("kind", "lift") in DT.KIND_KEYS + ["room"] else "lift"
        if self.kind == "room" and ROOM_PRESET in self.presets:
            self.preset = ROOM_PRESET           # v3: opening on Phòng kỹ thuật picks its preset straight away
        self.callout_id = 0
        self.new_mode = False
        self.parent_id = 0
        self.items = []
        self.item_idx = -1
        self.lv_from = u""
        self.lv_to = u""
        self.view_on = {}
        self.offer = None
        self._offers = {}
        self.offer_used = False
        self.kp_mode = "keep"          # keep | none | new | <existing keyplan name>
        self.kp_name = u""
        self.kp_link = u""
        self.first_number = u""
        self.tb_ticks = set()          # user 2026-11-06: all off until picked
        self.author_param = remembered("author_param", u"")
        self.author_value = remembered("author_value", u"")
        self.jobs_res = None
        self.jobs_key = None
        self.rf_on = True
        self.rf_mode = "ceiling"
        self.scans = {}                # level id -> scan result (or {"error"})
        self.picks = {}                # (mode, level id, row key) -> {"on", "type", "height"}
        self.map_level = 0
        self.annot_on = True
        self.tidy_on = True
        self.tidy_ask = False                   # never remembered on: moving views is a choice per run
        self.show_all = False
        self.mode = remembered("mode", "preset") if remembered("mode", "preset") in ("preset", "custom") \
            else "preset"
        self.groups = []                        # preset mode: find_items_levels items (+ "reuse_id")
        self.group_on = {}                      # index -> ticked
        self.c_tb = remembered("c_tb", u"") or u""
        try:
            import json
            self.c_rows = json.loads(remembered("c_rows", u"{}") or u"{}")
        except Exception:
            self.c_rows = {}
        # v3: settings edited on step 2 (scale, margin, tpl_copy, legends, ann, name_pattern, sheet_name);
        # Preset: changes from the preset for this run; Custom: its own, kept for the next Custom run (c_edit)
        try:
            import json
            self.c_edit = json.loads(remembered("c_edit", u"{}") or u"{}")
        except Exception:
            self.c_edit = {}
        self.edit = {}
        self.tab = "set"
        self.adv_sel = None
        self.co_mode = "select"
        self.legend_on = True
        self.rf_open = False
        self.confirm = None
        self.naming = None                      # None | "new" | "rename": the inline preset-name box is open
        self._apply_preset()
        if self.mode == "custom":
            self._enter_custom()
        self._pick_default_callout()
        if state:
            for k, v in state.items():
                setattr(self, k, v)
            self.jobs_res = None
        self.Width = 1040
        self.Height = 700
        self.MinWidth = 860
        self.MinHeight = 560
        self.ResizeMode = ResizeMode.CanResize
        self.WindowStartupLocation = WindowStartupLocation.CenterScreen
        self.FontFamily = ARIAL
        self.FontSize = 12
        self._build()
        self._refresh()

    # ------------------------------------------------------------------ texts / data
    def t(self, key):
        return TXT[self.lang].get(key, key)

    def _p(self):
        return self.presets.get(self.preset) or {}

    # v2 Custom (user 2026-11-11: "custom should have option out of the presets, hide the preset"): its own
    # title block and plans (suffix, template, plan / ceiling); no preset involved
    CUSTOM_PLANS = [(u"TƯỜNG, SÀN", "plan"), (u"TƯỜNG XÂY", "plan"), (u"LÁT SÀN", "plan"), (u"TRẦN", "ceiling")]

    def _enter_custom(self):
        """Custom: no preset; plans on/off and templates from the last Custom run (c_rows)."""
        self.preset = u""
        self._apply_preset()
        self.view_on = {}
        self.edit = dict(getattr(self, "c_edit", None) or {})
        for suf, vk in self.CUSTOM_PLANS:
            c = self.c_rows.get(suf)
            self.view_on[suf] = bool(c.get("on")) if c else suf in (u"TƯỜNG, SÀN", u"TRẦN")
        if self.kind == "stair" and not self.c_rows:
            self.view_on[u"TRẦN"] = False
        tbs = self._titleblocks()
        if self.c_tb not in tbs:
            self.c_tb = tbs[0] if tbs else u""
        if self.kp_mode == "keep":
            self.kp_mode = "none"

    def _custom_rows(self):
        out = []
        for suf, vk in self.CUSTOM_PLANS:
            c = self.c_rows.get(suf) or {}
            out.append([suf, c.get("tpl") or u"", vk, c.get("vt") or u""])
        return out

    def _plan_templates(self):
        if not hasattr(self, "_tpl_cache"):
            from pyrevit import DB
            names = set()
            for v in DB.FilteredElementCollector(self.doc).OfClass(DB.ViewPlan):
                if v.IsTemplate:
                    names.add(v.Name)
            self._tpl_cache = sorted(names)
        return self._tpl_cache

    def _titleblocks(self):
        if not hasattr(self, "_tb_cache"):
            import av_dan_trang as core
            self._tb_cache = [lab for lab, t in core.list_titleblocks(self.doc)]
        return self._tb_cache

    def _recipe(self):
        if self.mode == "custom":
            rows = self._custom_rows()
        else:
            rows = DT.recipe_rows(self._p(), all_rows=True)
            if self.offer_used and self.offer:
                rows = DT.apply_offer(rows, self.offer)
            fx = self._fixes()
            if fx:                              # picks made in the check list (user 2026-11-13)
                out = []
                for r in rows:
                    r = list(r)
                    if fx.get(u"tpl|" + r[0]):
                        r[1] = fx[u"tpl|" + r[0]]
                    if fx.get(u"vt|" + r[0]):
                        r[3] = fx[u"vt|" + r[0]]
                    out.append(r)
                rows = out
        return self._fill_templates(rows)

    # ---- check list picks (user 2026-11-13: "these should be selectable"): a preset item this model does not
    # have can be replaced by one it has, for this run (the preset itself is not changed)
    def _fixes(self):
        if self.mode == "custom":
            return {}
        if getattr(self, "fix", None) is None:
            self.fix = {}
        return self.fix

    # ---- v3 settings (step 2): edited values over the preset's -----------------------------------------
    def _sheet_scale(self):
        if self.edit.get("scale"):
            return int(self.edit["scale"])
        return int(self._p().get("scale") or 50)

    def _margin(self):
        if "margin" in self.edit:
            return self.edit["margin"]
        if self.mode == "custom":
            return 42.0                         # the user's P5 hand sheets, measured 2026-11-11 (sketch default)
        return self._p().get("annot_margin_mm")

    def _tpl_copy(self):
        if "tpl_copy" in self.edit:
            return bool(self.edit["tpl_copy"])
        return bool(self._p().get("tpl_scale_copy")) or self._auto_used()

    def _legends_now(self):
        if "legends" in self.edit:
            return list(self.edit["legends"])
        if self.mode == "custom":
            return []
        return self._legends_fixed()

    def _changed(self):
        """Changes from the preset for this run (Preset mode): edited settings + picks + plans ticked off."""
        if self.mode == "custom":
            return 0
        n = len([k for k in self.edit if k not in ("ann_open",)]) + len(self._fixes())
        for r in DT.recipe_rows(self._p()):
            if not self.view_on.get(r[0]):
                n += 1
        return n

    def _eff_scale(self, tname):
        """(scale the plan gets, template scale that wins or 0): a template locking another scale wins unless
        it is copied at the sheet's scale."""
        sc = self._sheet_scale()
        if not tname:
            return sc, 0
        try:
            import av_dan_trang as core
            if not hasattr(self, "_tmap"):
                self._tmap = core.template_map(self.doc)
            t = self._tmap.get(tname)
            if t is not None and core.template_locks_scale(t) and int(t.Scale) != sc:
                return (sc, int(t.Scale)) if self._tpl_copy() else (int(t.Scale), int(t.Scale))
        except Exception:
            pass
        return sc, 0

    def _legends_fixed(self):
        """The preset's legends with the picks applied ('-' = leave out)."""
        out = []
        fx = self._fixes()
        for n in self._p().get("legends") or ([self._p()["legend"]] if self._p().get("legend") else []):
            v = fx.get(u"lg|" + n)
            if v == u"-":
                continue
            out.append(v or n)
        return out

    def _fix_key(self, what, detail):
        """(key in self.fix, choices) for a check row that can be picked, else (None, None)."""
        import av_dan_trang as core
        if what == "titleblock":
            return u"tb", self._titleblocks()
        if what in ("view_type", "template", "template_scale"):
            suf = detail.split(u": ")[0]
            kind = u"plan"
            for r in DT.recipe_rows(self._p(), all_rows=True):
                if r[0] == suf:
                    kind = r[2] or u"plan"
            if what == "view_type":
                return u"vt|" + suf, core.list_view_family_types(self.doc, "ceiling" if kind == "ceiling" else "plan")
            return u"tpl|" + suf, self._tpl_choices(suf)[1:]
        if what == "legend":
            fx = self._fixes()
            orig = detail
            for k, v in fx.items():             # a picked legend shows its new name: find the preset's name
                if k.startswith(u"lg|") and v == detail:
                    orig = k[3:]
            if not hasattr(self, "_lg_cache"):
                self._lg_cache = core.list_legends(self.doc)
            return u"lg|" + orig, [self.t("lg_out")] + self._lg_cache
        return None, None

    def _fix_handler(self, key, choices, first_is_out=False):
        @safe
        def h(s, e):
            if self._building:
                return
            i = s.SelectedIndex - 1                 # index 0 = "— choose —"
            if 0 <= i < len(choices):
                self._fixes()[key] = u"-" if (first_is_out and i == 0) else choices[i]
            else:
                self._fixes().pop(key, None)
            self.jobs_res = None
            self._refresh()
        return h

    def _check_ui(self, b, all_rows=True, only=None):
        """The check list; a missing title block / view type / template / legend gets a list of this model's own
        to pick from (picked ones stay pickable, to change them again). only = these kinds of row."""
        fx = self._fixes()
        for st, what, detail in self._check():
            if only and what not in only:
                continue
            key, choices = self._fix_key(what, detail) if self.mode != "custom" else (None, None)
            picked = key is not None and fx.get(key)
            if st == "ok" and not all_rows and not picked:
                continue
            mark = {"ok": u"✓", "warn": u"!", "bad": u"✕"}[st]
            line = self._text(u"%s  %s: %s" % (mark, CHECK_WORDS.get(what, what), detail), STATUS_BRUSH[st],
                              wrap=True, margin=Thickness(0, 0, 0, 2))
            if key is None or (st == "ok" and not picked) or what == "template_scale":
                b.Children.Add(line)
                continue
            out_first = key.startswith(u"lg|")
            cur = fx.get(key) or u""
            opts = [self.t("tpl_choose")] + list(choices)
            if cur == u"-" and out_first:
                idx = 1
            elif cur in choices:
                idx = 1 + list(choices).index(cur)
            else:
                idx = 0
            cb = self._combo(opts, idx, self._fix_handler(key, list(choices), out_first), 300)
            line.Width = 330
            b.Children.Add(self._row(line, cb))

    def _fill_templates(self, rows):
        """A preset plan row with no template takes the one the user chose in the window (tpl_pick).
        G19 2026-11-11: the THANG MÁY preset had none -> sections, grids and reference planes all showed and
        the views were 1305 mm wide; with TC.05 / TC.06 they are 135 mm. User: no preset template -> ask
        (never picked silently)."""
        self._auto_tpl = {}
        picks = getattr(self, "tpl_pick", None) or {}
        out = []
        for r in rows:
            r = list(r)
            if not r[1] and r[2] in ("plan", "ceiling") and picks.get(r[0]) and self.mode != "custom":
                r[1] = picks[r[0]]
                self._auto_tpl[r[0]] = r[1]
            out.append(r)
        return out

    def _missing_tpl(self):
        """Ticked plan rows still without a view template (blocks the step until one is chosen)."""
        out = []
        for r in self._recipe():
            if self.view_on.get(r[0]) and r[2] in ("plan", "ceiling") and not r[1]:
                out.append(r[0])
        return out

    def _tpl_choices(self, suf):
        """[placeholder] + the model's plan templates, the likely office one (DT.suggest_template) first."""
        names = list(self._plan_templates())
        s = DT.suggest_template(names, suf)
        if s:
            names.remove(s)
            names.insert(0, s)
        return [self.t("tpl_choose")] + names

    def _tpl_pick_handler(self, suf, choices):
        @safe
        def h(s, e):
            if self._building:
                return
            i = s.SelectedIndex
            if not hasattr(self, "tpl_pick") or self.tpl_pick is None:
                self.tpl_pick = {}
            self.tpl_pick[suf] = choices[i] if 0 < i < len(choices) else u""
            self.jobs_res = None
            self._refresh()
        return h

    def _auto_used(self):
        self._recipe()
        for k in self._auto_tpl:
            if self.view_on.get(k):
                return True
        return False

    def _apply_preset(self):
        p = self._p()
        self.view_on = {}
        for r in DT.recipe_rows(p):
            self.view_on[r[0]] = True
        self.iso = bool(p.get("wz_iso"))
        self.per_sheet = u"%s" % (p.get("lv_per_sheet") or "auto")
        self.code = None                # None = from the callout's name (callout_code)
        self.gd = p.get("val_gd") or u""
        self.tm = p.get("val_tm") or u""
        self.offer_used = False
        self.kp_mode = "keep"
        self.jobs_res = None
        if self.mode != "custom":
            self.edit = {}                      # v3: changes belong to the preset they were made on

    def _callouts(self, any_kind=False):
        """Plan callouts of this kind (kind = from the name). any_kind (v2, user 2026-11-11: 'HẦM 1(1) -
        Callout 1' was not offered): also those whose name says nothing, after the matching ones."""
        out, rest = [], []
        for c in self.setup.get("callouts") or []:
            if c.get("view_type") != "plan":
                continue
            if c.get("kind") == self.kind:
                out.append(c)
            elif any_kind and c.get("kind") != "apt":
                rest.append(c)
        return out + rest

    def _pick_default_callout(self):
        cs = self._callouts()
        self.callout_id = cs[0]["id"] if cs else 0
        self.new_mode = False
        self._levels_for_callout()

    def _callout(self):
        for c in self.setup.get("callouts") or []:
            if c["id"] == self.callout_id:
                return c
        return None

    def _levels_for_callout(self):
        c = self._callout()
        if c is not None and c.get("level"):
            self.lv_from = self.lv_to = c["level"]
        elif self.new_mode and self.parent_id:
            v = self.doc.GetElement(DT.eid(self.parent_id))
            if v is not None and v.GenLevel is not None:
                self.lv_from = self.lv_to = v.GenLevel.Name
        self.jobs_res = None
        self.scans = {}

    def _level_by_name(self, name):
        for l in self.levels:
            if l["name"] == name:
                return l
        return None

    def _keyplans(self):
        """Keyplan legend names (read once: keyplan_info reads every legend): the Keyplan tool's first, then
        (2026-11-17, user: "there's no option for premade keyplan legend") the model's other legends, keyplan-like
        names first. Those are placed as they are; the mark over the callout needs a Keyplan-tool keyplan."""
        if not hasattr(self, "_kp_cache"):
            import av_dan_trang as core
            tool = [n for n, i in core.list_keyplans(self.doc)]
            others = core.premade_keyplans(self.doc, tool)
            self._kp_premade = set(others)
            self._kp_cache = tool + others
        return self._kp_cache

    def _kp_label(self, name):
        return name + (self.t("kp_premade") if name in getattr(self, "_kp_premade", ()) else u"")

    def _check(self):
        p = self._p()
        key = (self.preset, self.offer_used, repr(self._recipe()), repr(sorted(self.view_on.items())),
               self.mode, self.c_tb, repr(sorted(self._fixes().items())), repr(sorted(self.edit.items())))
        if getattr(self, "_check_key", None) != key:
            pp = dict(p, **self._tb_override())
            pp["legends"] = self._legends_now()
            pp["legend"] = u""
            self._check_rows = DT.check_preset(self.doc, pp,
                                               [r for r in self._recipe() if self.view_on.get(r[0])],
                                               self._sheet_scale(), keyplans=self._keyplans())
            self._check_key = key
        rows = self._check_rows
        out = []
        for st, what, detail in rows:
            if what == "keyplan" and self.kp_mode != "keep":
                continue
            out.append((st, what, detail))
        return out

    def _tb_override(self):
        if self.mode == "custom" and self.c_tb:
            return {"titleblock": self.c_tb}
        if self._fixes().get(u"tb"):
            return {"titleblock": self._fixes()[u"tb"]}
        if self.offer_used and self.offer and self.offer.get("titleblock"):
            return {"titleblock": self.offer["titleblock"]}
        return {}

    def _tb_label(self):
        import av_dan_trang as core
        return self._tb_override().get("titleblock") or self._p().get("titleblock") or \
            core.DEFAULTS["titleblock"]

    def _tb_full_label(self):
        import av_dan_trang as core
        t = core.find_titleblock(self.doc, {"titleblock": self._tb_label()})
        return core.titleblock_label(t) if t is not None else u""

    def _overrides(self):
        o = {}
        o.update(self._tb_override())
        if self.mode == "custom":
            o["recipe"] = [r for r in self._recipe() if self.view_on.get(r[0])]
        elif (self.offer_used and self.offer) or self._auto_used() or \
                [k for k in self._fixes() if k.startswith(u"tpl|") or k.startswith(u"vt|")]:
            o["recipe"] = [r for r in self._recipe() if self.view_on.get(r[0])]
        if self.mode == "custom" or "legends" in self.edit or \
                [k for k in self._fixes() if k.startswith(u"lg|")]:
            o["legends"] = self._legends_now()
            o["legend"] = u""
        # v3 step-2 settings
        if self.mode == "custom" or self.edit.get("scale"):
            o["scale"] = self._sheet_scale()
        if self.mode == "custom" or "margin" in self.edit:
            o["annot_margin_mm"] = self._margin()
        if self.mode == "custom" or "tpl_copy" in self.edit or self._auto_used():
            # the suggested office templates lock their own scale (TC.05 / TC.06 at 1:150 on G19): copied at
            # the sheet's scale unless the user unticks it. Originals untouched.
            o["tpl_scale_copy"] = self._tpl_copy()
        for key in ("trim_grids", "kp_by_level"):   # 2026-11-17 Dàn trang hoàn thiện's new preset options
            if key in self.edit:
                o[key] = bool(self.edit[key])
        room = self.kind == "room" and self._multi()
        if self.mode == "custom" or room:       # no preset / Phòng kỹ thuật: say everything about the location view
            kp = self.kp_name if self.kp_mode == "new" else (self.kp_mode if self.kp_mode not in
                                                                ("keep", "none", "new") else u"")
            if kp:
                # Phòng kỹ thuật: every room on the sheet is marked with its name (user 2026-11-13: "no keymap")
                o.update({"location": True, "location_kind": "keyplan", "keyplan": kp, "mark": "line" if room
                          else "auto", "mark_shape": "outline", "mark_label": room})
            else:
                o["location"] = False
            return o
        if self.kp_mode == "none":
            o["location"] = False
        else:
            kp = self.kp_name if (self.kp_mode == "new" and self.kp_name) else \
                (self.kp_mode if self.kp_mode not in ("keep", "none", "new") else u"")
            if kp:
                # 2026-11-17 (user, G19 ACD.04: "the tool didn't use the keyplan legend I made"): only the name was
                # sent, so a preset whose location is a floor-plan copy kept making 'VỊ TRÍ' plans. A keyplan picked
                # here now IS the location; the mark follows the preset's when it had one.
                p = self._p()
                o.update({"location": True, "location_kind": "keyplan", "keyplan": kp,
                          "mark": p.get("wz_mark") or "auto", "mark_shape": p.get("wz_mark_shape") or "outline",
                          "mark_label": bool(p.get("wz_mark_label", True))})
        return o

    def _views(self):
        return [r[0] for r in self._recipe() if self.view_on.get(r[0])]

    def _job_cfg(self, callout_id=None, levels=None):
        import av_dan_trang as core
        cfg = {"callout_id": callout_id or self.callout_id, "preset": self.preset,
               "no_preset": self.mode == "custom",
               "levels": list(levels or [self.lv_from, self.lv_to]),
               "per_sheet": self.per_sheet, "views": self._views(), "overrides": self._overrides(),
               "iso": self.iso}
        if self.first_number and not self.iso:
            cfg["first_number"] = self.first_number
        if self.code and not callout_id:        # groups: each callout gives its own code
            cfg["code"] = self.code
        if not self.iso:
            sp = {}
            if self.gd:
                sp[core.SHEET_PARAMS[0]] = self.gd
            if self.tm:
                sp[core.SHEET_PARAMS[1]] = self.tm
            cfg["sheet_params"] = sp
        return cfg

    def _code_default(self):
        import av_dan_trang as core
        c = self._callout()
        return core.callout_code(c["name"]) if c else u""

    # ------------------------------------------------------------------ v2: preset groups / custom level
    def _multi(self):
        return self.mode == "preset"

    def _on_groups(self):
        return [self.groups[i] for i in range(len(self.groups)) if self.group_on.get(i)]

    def _active_plan(self):
        """(view, level name) of the open floor plan, else (None, u"")."""
        from pyrevit import DB
        try:
            v = self.uidoc.ActiveView
        except Exception:
            v = None
        if v is not None and isinstance(v, DB.ViewPlan) and not v.IsTemplate and v.GenLevel is not None:
            return v, v.GenLevel.Name
        return None, u""

    def _callout_box(self, cid):
        """Model-space box [x0, y0, x1, y1] mm of a callout's crop (None if unknown)."""
        v = self.doc.GetElement(DT.eid(cid))
        try:
            cb = v.CropBox
            tr = cb.Transform
            xs, ys = [], []
            for x in (cb.Min.X, cb.Max.X):
                for y in (cb.Min.Y, cb.Max.Y):
                    from pyrevit import DB
                    p = tr.OfPoint(DB.XYZ(x, y, 0))
                    xs.append(p.X * DT.FT)
                    ys.append(p.Y * DT.FT)
            return [min(xs), min(ys), max(xs), max(ys)]
        except Exception:
            return None

    def _find_groups(self):
        """Callout tool over the picked levels (read only): one item per core / stair and group of levels.
        An existing callout of this kind on the group's lowest level at the same spot is reused."""
        import av_callout_core as CC
        names = [l["name"] for l in self.levels]
        if self.lv_from not in names or self.lv_to not in names:
            return
        i0, i1 = sorted([names.index(self.lv_from), names.index(self.lv_to)])
        want = set(names[i0:i1 + 1])
        from pyrevit import DB
        lvs = [l for l in DB.FilteredElementCollector(self.doc).OfClass(DB.Level) if l.Name in want]
        plans = CC.level_plans(self.doc)
        d = CC.DEFAULTS
        if self.kind == "room":                 # Phòng kỹ thuật (2026-11-13): the Callout tool's own room finding
            items, notes = CC.find_items_levels(self.doc, lvs, plans, float(d.get("margin_mm") or 0), self.lang,
                                                {"pattern_room": d["pattern_room"]}, kinds=["room"],
                                                rooms={"skip": [], "in_core": False})
        else:
            items, notes = CC.find_items_levels(self.doc, lvs, plans, float(d.get("margin_mm") or 0), self.lang,
                                                {"pattern_core": d["pattern_core"], "pattern_stair": d["pattern_stair"]},
                                                kinds=["stair" if self.kind == "stair" else "core"])
        cos = self._callouts(any_kind=True)
        for it in items:
            it["reuse_id"] = 0
            for c in cos:
                if c.get("level") != it.get("level_name"):
                    continue
                b = self._callout_box(c["id"])
                if b is not None and CC._overlap(b, it["box"]) >= CC.TRACK_SHARE:
                    it["reuse_id"] = c["id"]
                    it["reuse_name"] = c["name"]
                    break
        if self.kind == "room":
            # one existing callout can hold several found rooms (G19 'P. QUẠT THẢI + P. KÍCH SÓNG'): it goes
            # on the sheet once (practice run 2026-11-13 placed it twice)
            seen, kept = set(), []
            for it in items:
                if it.get("reuse_id"):
                    if it["reuse_id"] in seen:
                        continue
                    seen.add(it["reuse_id"])
                kept.append(it)
            items = kept
        self.groups = items
        self.group_on = dict((i, True) for i in range(len(items)))
        self.jobs_res = None
        return notes

    def _room_h_handler(self, md):
        @safe
        def h(s, e):
            if not hasattr(self, "room_h") or self.room_h is None:
                self.room_h = {}
            self.room_h[md] = s.Text
        return h

    def _room_auto_h(self):
        out = {}
        for md, txt in (getattr(self, "room_h", None) or {}).items():
            try:
                if (txt or u"").strip():
                    out[md] = float(txt.replace(u",", u"."))
            except ValueError:
                pass
        return out

    def _room_levels(self):
        """Phòng kỹ thuật: [(level name, [ticked room groups])], low to high. A room found on several levels
        alike goes on its lowest level's sheet."""
        names = [l["name"] for l in self.levels]
        by = {}
        for g in self._on_groups():
            by.setdefault(g.get("level_name") or (g.get("levels") or [u""])[0], []).append(g)
        return sorted(by.items(), key=lambda kv: names.index(kv[0]) if kv[0] in names else 0)

    def _room_jobs(self, force=False):
        """Preview for Phòng kỹ thuật: one line per level (how many sheets is decided at Create by the room
        sizes). The preset's numbering is checked on one existing room callout when there is one."""
        key = repr([(lv, [g.get("name") for g in gs]) for lv, gs in self._room_levels()]) + repr(self._job_cfg(-1))
        if not force and self.jobs_res is not None and key == self.jobs_key:
            return self.jobs_res
        res = {"jobs": [], "ask": [], "sheets": [], "notes": []}
        num = u""
        for lv, gs in self._room_levels():
            reuse = [g for g in gs if g.get("reuse_id")]
            if reuse and not num:
                try:
                    r = self.jobber(self._job_cfg(reuse[0]["reuse_id"], [lv, lv]))
                    res["ask"].extend(r.get("ask") or [])
                    if r.get("sheets"):
                        num = r["sheets"][0].get("number") or u""
                except Exception as err:
                    res["ask"].append(u"%s" % err)
            elif num:
                num = DT.next_number(num)
            res["sheets"].append({"number": num or u"…", "name": u"%s %s" % (DT.room_name_base(self._p()), lv),
                                  "views": 2 * len(gs),
                                  "levels": [g.get("name") or u"?" for g in gs]})
            res["notes"].append(self.t("room_lv") % (lv, len(gs)))
        self.jobs_res = res
        self.jobs_key = key
        return res

    def _group_cfgs(self):
        """[(label, job cfg or None)] per ticked group (None = callout made at Create)."""
        out = []
        for g in self._on_groups():
            lv = g.get("levels") or []
            if g.get("reuse_id") and lv:
                out.append((g["name"], self._job_cfg(g["reuse_id"], [lv[0], lv[-1]])))
            else:
                out.append((g["name"], None))
        return out

    def _jobs(self, force=False):
        """19_/03_build_jobs for the current choices (cached on the inputs). None without a callout."""
        if self._multi() and self.kind == "room":
            return self._room_jobs(force)
        if self._multi():
            key = repr([(n, sorted(c.items()) if c else None) for n, c in self._group_cfgs()])
            if force or self.jobs_res is None or key != self.jobs_key:
                res = {"jobs": [], "ask": [], "sheets": [], "notes": []}
                for n, c in self._group_cfgs():
                    if c is None:
                        res["notes"].append(self.t("later_jobs") % n)
                        continue
                    try:
                        r = self.jobber(c)
                    except Exception as err:
                        r = {"ask": [u"%s: %s" % (n, err)]}
                    for k in ("jobs", "sheets", "notes"):
                        res[k].extend(r.get(k) or [])
                    if r.get("suggest"):            # 2026-11-17: suggested levels, one summary per group
                        res.setdefault("suggests", []).append((n, r["suggest"]))
                    if r.get("sheets"):             # 2026-11-17 paper fit: every group must allow the scale
                        res.setdefault("papers", []).append(r.get("paper"))
                    res["ask"].extend([u"%s: %s" % (n, a) for a in (r.get("ask") or [])])
                # each group was numbered alone (all from the same next free number): the run makes them one
                # after the other, so show them in sequence (P5 test 2026-11-11: 6 x ACD.11.03)
                seen = set()
                prev = None
                for s in res["sheets"]:
                    if prev is not None and s.get("number") in seen:
                        s["number"] = DT.next_number(prev)
                    seen.add(s.get("number"))
                    prev = s.get("number")
                self.jobs_res = res
                self.jobs_key = key
            return self.jobs_res
        if self.new_mode or not self.callout_id:
            return None
        key = repr(sorted(self._job_cfg().items()))
        if force or self.jobs_res is None or key != self.jobs_key:
            try:
                self.jobs_res = self.jobber(self._job_cfg())
            except Exception as err:
                self.jobs_res = {"jobs": [], "ask": [u"%s" % err], "sheets": [], "notes": []}
            self.jobs_key = key
        return self.jobs_res

    def _job_levels(self):
        """[(level id, level name, callout id or 0)] of the planned sheets."""
        out = []
        jr = self.jobs_res or {}
        for j in jr.get("jobs") or []:
            for e in j.get("levels") or []:
                cid = e.get("callout_id") or 0
                lid = 0
                if cid:
                    v = self.doc.GetElement(DT.eid(cid))
                    if v is not None and v.GenLevel is not None:
                        lid = DT.iv(v.GenLevel.Id)
                elif e.get("level_id"):
                    lid = int(e["level_id"])
                elif e.get("host_plan_id"):
                    hp = self.doc.GetElement(DT.eid(e["host_plan_id"]))
                    if hp is not None and hp.GenLevel is not None:
                        lid = DT.iv(hp.GenLevel.Id)
                name = u""
                for l in self.levels:
                    if l["id"] == lid:
                        name = l["name"]
                out.append((lid, name, cid))
        return out

    def _rf_modes(self):
        out = []
        for s in self._views():
            k = DT.plan_kind_of_text(s)
            if k == "tran" and self.kind != "stair":
                out.append("ceiling")
            if k in ("lat_san", "tuong_san"):      # tuong_san: MB TƯỜNG, SÀN (2026-11-11)
                out.append("floor")
        return out

    def _choices(self, mode):
        key = "_ch_" + mode
        if not hasattr(self, key):
            setattr(self, key, DT.finish_choices(self.doc, mode))
        return getattr(self, key)

    def _default_h(self, mode, lid, tname):
        names, best, mdef = self._choices(mode)
        lv = self.doc.GetElement(DT.eid(lid)) if lid else None
        h = DT.default_height(self.doc, lv, mode, tname, mdef)
        return u"" if h is None else u"%d" % int(round(h))

    def _too_big(self, lid, row):
        """A space larger than the callout's crop (e.g. the open basement around the core, P5 S08 4231 m2,
        dry run 2026-11-06) is not this core's room: never ticked by default."""
        sc = self.scans.get(lid) or {}
        crop = sc.get("crop")
        if not crop:
            return False
        crop_m2 = abs((crop[2] - crop[0]) * (crop[3] - crop[1])) * (DT.FT / 1000.0) ** 2
        return (row.get("area_m2") or 0) > crop_m2

    def _pick(self, mode, lid, row):
        key = (mode, lid, row["key"])
        if key not in self.picks:
            names, best, mdef = self._choices(mode)
            on = row.get("status") == "none" if mode == "floor" else True
            if self._too_big(lid, row):
                on = False
            self.picks[key] = {"on": on, "type": best, "height": self._default_h(mode, lid, best)}
        return self.picks[key]

    # ------------------------------------------------------------------ parts
    def _status(self, text, brush=None):
        self.status.Text = text
        self.status.Foreground = brush or GREY

    def _text(self, text, brush=None, size=None, bold=False, margin=None, wrap=True):
        tb = TextBlock()
        tb.Text = text
        if brush is not None:
            tb.Foreground = brush
        if size:
            tb.FontSize = size
        if bold:
            tb.FontWeight = FontWeights.Bold
        if wrap:
            tb.TextWrapping = TextWrapping.Wrap
        tb.Margin = margin or Thickness(0, 0, 0, 4)
        return tb

    def _chip(self, text, on, handler, tip=None, enabled=True):
        chip = Border()
        chip.CornerRadius = CornerRadius(12)
        chip.Padding = Thickness(12, 4, 12, 4)
        chip.Margin = Thickness(0, 0, 6, 6)
        chip.BorderThickness = Thickness(1)
        chip.BorderBrush = BLUE if on else LINE
        chip.Background = BLUE if on else Brushes.White
        label = TextBlock()
        label.Text = text
        label.Foreground = Brushes.White if on else (Brushes.Black if enabled else GREY)
        chip.Child = label
        if tip:
            chip.ToolTip = tip
        if enabled and handler is not None:
            chip.Cursor = Cursors.Hand
            chip.MouseLeftButtonUp += handler
        return chip

    def _button(self, text, handler, main=False):
        btn = Button()
        btn.Content = text
        btn.Padding = Thickness(16, 5, 16, 5)
        btn.Margin = Thickness(6, 0, 0, 0)
        btn.MinWidth = 80
        if main:
            btn.Background = BLUE
            btn.Foreground = Brushes.White
            btn.BorderBrush = BLUE
            btn.FontWeight = FontWeights.Bold
        btn.Click += handler
        return btn

    def _combo(self, labels, index, handler, width=260):
        cb = ComboBox()
        cb.Width = width
        cb.Margin = Thickness(0, 0, 8, 6)
        cb.HorizontalAlignment = HorizontalAlignment.Left
        for lab in labels:
            cb.Items.Add(lab)
        if 0 <= index < len(labels):
            cb.SelectedIndex = index
        cb.SelectionChanged += handler
        return cb

    def _edit_combo(self, values, text, handler, width=260):
        cb = ComboBox()
        cb.IsEditable = True
        cb.Width = width
        cb.Margin = Thickness(0, 0, 8, 6)
        for v in values:
            cb.Items.Add(v)
        cb.Text = text or u""
        cb.AddHandler(TextBox.TextChangedEvent, TextChangedEventHandler(handler))
        cb.SelectionChanged += handler
        return cb

    def _row(self, *kids):
        sp = StackPanel()
        sp.Orientation = Orientation.Horizontal
        sp.Margin = Thickness(0, 0, 0, 4)
        for k in kids:
            sp.Children.Add(k)
        return sp

    def _label(self, text, width=110):
        tb = self._text(text, GREY, wrap=False, margin=Thickness(0, 3, 6, 0))
        tb.Width = width
        return tb

    def _section(self, text):
        return self._text(text, bold=True, size=13, margin=Thickness(0, 10, 0, 6))

    # ------------------------------------------------------------------ frame
    def _build(self):
        self.Title = self.t("title")
        root = DockPanel()
        head = DockPanel()
        head.Margin = Thickness(14, 10, 14, 6)
        self.lang_panel = StackPanel()
        self.lang_panel.Orientation = Orientation.Horizontal
        DockPanel.SetDock(self.lang_panel, Dock.Right)
        head.Children.Add(self.lang_panel)
        self.title_tb = self._text(u"", bold=True, size=16, wrap=False)
        DockPanel.SetDock(self.title_tb, Dock.Top)
        head.Children.Add(self.title_tb)
        self.bar = StackPanel()
        self.bar.Orientation = Orientation.Horizontal
        head.Children.Add(self.bar)
        DockPanel.SetDock(head, Dock.Top)
        root.Children.Add(head)
        foot = DockPanel()
        foot.Margin = Thickness(14, 6, 14, 10)
        self.btns = StackPanel()
        self.btns.Orientation = Orientation.Horizontal
        DockPanel.SetDock(self.btns, Dock.Right)
        foot.Children.Add(self.btns)
        self.status = self._text(u"", GREY, wrap=True)
        self.status.VerticalAlignment = VerticalAlignment.Center
        foot.Children.Add(self.status)
        DockPanel.SetDock(foot, Dock.Bottom)
        root.Children.Add(foot)
        side = Border()
        side.Width = 360
        side.Background = LIGHT
        side.Padding = Thickness(12)
        side.Margin = Thickness(0, 0, 14, 0)
        sv2 = ScrollViewer()
        sv2.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        self.live = StackPanel()
        sv2.Content = self.live
        side.Child = sv2
        DockPanel.SetDock(side, Dock.Right)
        root.Children.Add(side)
        sv = ScrollViewer()
        sv.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        sv.Margin = Thickness(14, 0, 10, 0)
        self.body = StackPanel()
        sv.Content = self.body
        root.Children.Add(sv)
        self.Content = root

    def _refresh(self):
        self._building = True
        try:
            self.Title = self.t("title")
            self.title_tb.Text = self.t("title")
            self.lang_panel.Children.Clear()
            for code in ("en", "vi"):
                self.lang_panel.Children.Add(self._chip(code.upper(), self.lang == code, self._lang_handler(code)))
            self.bar.Children.Clear()
            self.step = max(1, min(3, self.step))
            for no in (1, 2, 3, 4):                 # v3: 4 = Run (Create on Preview)
                txt = self.t("s%d" % no)
                if no in self.done and no != self.step:
                    txt = u"✓ " + txt
                self.bar.Children.Add(self._chip(txt, no == self.step, self._goto_handler(no) if no < 4 else None,
                                                 enabled=no < 4))
            self.body.Children.Clear()
            [self._page_start, self._page_settings, self._page_preview][self.step - 1]()
            self._live()
            self.btns.Children.Clear()
            self.btns.Children.Add(self._button(self.t("cancel"), self.on_cancel))
            if self.step > 1:
                self.btns.Children.Add(self._button(self.t("back"), self.on_back))
            if self.step < 3:
                self.btns.Children.Add(self._button(self.t("next"), self.on_next, main=True))
            else:
                self.btns.Children.Add(self._button(self.t("create"), self.on_create, main=True))
        finally:
            self._building = False

    # ------------------------------------------------------------------ pages
    # v2 step 1: Preset | Custom, kind, preset (Custom may start from the tool defaults)
    def _page_start(self):
        b = self.body
        wp = WrapPanel()
        wp.Children.Add(self._chip(self.t("m_preset"), self.mode == "preset", self._mode_set("preset"),
                                   tip=self.t("m_preset_tip")))
        wp.Children.Add(self._chip(self.t("m_custom"), self.mode == "custom", self._mode_set("custom"),
                                   tip=self.t("m_custom_tip")))
        b.Children.Add(wp)
        b.Children.Add(self._text(self.t("m_preset_tip" if self.mode == "preset" else "m_custom_tip"), GREY))
        b.Children.Add(self._section(self.t("kind")))
        wp = WrapPanel()
        kinds = ["lift", "stair", "room"] if self.mode == "preset" else DT.KIND_KEYS
        for k in kinds:
            wp.Children.Add(self._chip(self.t(k), self.kind == k, self._kind_handler(k)))
        b.Children.Add(wp)
        if self.mode == "custom":               # user 2026-11-11: own settings, no preset shown
            return
        # v3 (preset sketch): preset + Rename / Delete; the check is summed up here, picked on Settings
        b.Children.Add(self._section(self.t("preset")))
        labels = list(self.preset_names) or [self.t("no_preset")]
        idx = self.preset_names.index(self.preset) if self.preset in self.preset_names else 0
        self.cb_preset = self._combo(labels, idx, self.on_preset, 360)
        row = self._row(self.cb_preset)
        if self.preset:
            row.Children.Add(self._button(self.t("rename"), self.on_rename))
            row.Children.Add(self._button(self.t("delete"), self.on_delete))
        b.Children.Add(row)
        if self.naming == "rename":
            self._name_box(b, self.preset)
        bad = [x for x in self._check() if x[0] == "bad"]
        if bad:
            b.Children.Add(self._text(self.t("start_check") % len(bad), ORANGE))
        else:
            b.Children.Add(self._text(self.t("start_ok"), GREEN))
        if self.confirm and self.confirm[0] == "del":
            b.Children.Add(self._text(self.t("sure_del") % self.preset, RED))

    # ------------------------------------------------------------------ v3 step 2: Settings | Advanced
    def _page_settings(self):
        b = self.body
        wp = WrapPanel()
        wp.Children.Add(self._chip(self.t("tab_set"), self.tab != "adv", self._tab_handler("set")))
        wp.Children.Add(self._chip(self.t("tab_adv"), self.tab == "adv", self._tab_handler("adv")))
        if self.mode != "custom":
            n = self._changed()
            if n:
                wp.Children.Add(self._text(u"   " + self.t("changed") % n, BLUE, wrap=False,
                                           margin=Thickness(6, 4, 0, 0)))
        b.Children.Add(wp)
        if self.tab == "adv":
            self._settings_advanced(b)
        else:
            self._settings_main(b)
        # preset buttons (sketches: Update preset / Save as new; Custom: Save as preset)
        row = self._row()
        row.Margin = Thickness(0, 12, 0, 4)
        if self.mode == "custom":
            row.Children.Add(self._button(self.t("save_as"), self.on_save_new))
        else:
            if self.preset:
                row.Children.Add(self._button(self.t("upd"), self.on_update))
            row.Children.Add(self._button(self.t("save_new"), self.on_save_new))
        b.Children.Add(row)
        if self.naming == "new":
            self._name_box(b, u"")
        if self.confirm and self.confirm[0] == "upd":
            b.Children.Add(self._text(self.t("sure_upd") % self.preset, RED))

    def _settings_main(self, b):
        # 1 · Location / What and where
        if self.mode == "custom":
            v, lname = self._active_plan()
            b.Children.Add(self._section(self.t("loc") % (lname or u"-")))
            if v is None:
                b.Children.Add(self._text(self.t("no_plan"), RED))
            else:
                self.lv_from = self.lv_to = lname
                wp = WrapPanel()
                wp.Children.Add(self._chip(self.t("sel_co"), self.co_mode != "draw", self._co_mode_handler("select")))
                wp.Children.Add(self._chip(self.t("draw_own"), self.co_mode == "draw", self._co_mode_handler("draw")))
                b.Children.Add(wp)
                if self.co_mode == "draw":
                    btn = self._button(self.t("draw"), self.on_draw)
                    btn.ToolTip = self.t("draw_tip")
                    b.Children.Add(self._row(btn))
                    if self.new_mode and 0 <= self.item_idx < len(self.items):
                        b.Children.Add(self._text(self.t("drawn") % self.items[self.item_idx].get("name"), BLUE))
                else:
                    cs = [c for c in self._callouts(any_kind=True) if c.get("level") == lname]
                    labels, idx = [], -1
                    for i in range(len(cs)):
                        labels.append(cs[i]["name"])
                        if cs[i]["id"] == self.callout_id and not self.new_mode:
                            idx = i
                    self._custom_cos = cs
                    self.cb_callout = self._combo(labels, idx, self.on_custom_callout, 380)
                    pick = self._button(self.t("pick_view"), self.on_pick)
                    pick.ToolTip = self.t("pick_tip")
                    b.Children.Add(self._row(self.cb_callout, pick))
        else:
            b.Children.Add(self._section(self.t("where")))
            names = [l["name"] for l in self.levels]
            fi = names.index(self.lv_from) if self.lv_from in names else -1
            ti = names.index(self.lv_to) if self.lv_to in names else -1
            self.cb_from = self._combo(names, fi, self.on_from, 150)
            self.cb_to = self._combo(names, ti, self.on_to, 150)
            btn = self._button(self.t("find_lv"), self.on_find_levels)
            btn.ToolTip = self.t("find_lv_tip")
            b.Children.Add(self._row(self._label(self.t("levels"), 80), self.cb_from, self._label(self.t("to"), 30),
                                     self.cb_to, btn))
            if not self.groups:
                b.Children.Add(self._text(self.t("grp_none"), GREY))
            for i in range(len(self.groups)):
                g = self.groups[i]
                cbx = CheckBox()
                cbx.IsChecked = bool(self.group_on.get(i))
                cbx.Margin = Thickness(0, 3, 6, 0)
                cbx.Click += self._group_handler(i)
                how = self.t("grp_reuse") % g.get("reuse_name") if g.get("reuse_id") else self.t("grp_new")
                lab = self._text(u"%s  ·  %s  ·  %s" % (g.get("name") or u"?",
                                                        self.t("grp_n") % len(g.get("levels") or []), how),
                                 wrap=False, margin=Thickness(0, 3, 6, 0))
                if g.get("why"):
                    lab.ToolTip = u", ".join([u"%s" % w for w in g["why"]])
                b.Children.Add(self._row(cbx, lab))
            # preset items this model doesn't have: pick one of its own (check list, 2026-11-13)
            # templates and the title block are picked in their own rows below (marked red there)
            bad = [x for x in self._check() if x[0] != "ok" and x[1] in ("view_type", "legend")]
            if bad:
                b.Children.Add(self._text(self.t("missing"), RED, margin=Thickness(0, 8, 0, 2)))
                self._check_ui(b, all_rows=False, only=("view_type", "legend"))
        # 2 · Plans on the sheet: tick, kind, template, scale (with warning)
        b.Children.Add(self._section(self.t("plans")))
        b.Children.Add(self._row(self._label(u"", 24), self._label(self.t("col_kind"), 110),
                                 self._label(self.t("col_tpl"), 330), self._label(self.t("col_scale"), 80)))
        rows = self._recipe()
        sc = self._sheet_scale()
        for r in rows:
            suf = r[0]
            cbx = CheckBox()
            cbx.IsChecked = bool(self.view_on.get(suf))
            cbx.Margin = Thickness(0, 3, 6, 0)
            cbx.Width = 18
            cbx.Click += self._plan_on_handler(suf)
            lab = self._text(suf, wrap=False, margin=Thickness(0, 3, 6, 0))
            lab.Width = 110
            ch = self._tpl_choices(suf)                 # [— choose —] + model templates, office one first
            cur = r[1] or u""
            cb = self._combo(ch, ch.index(cur) if cur in ch else 0, self._plan_tpl_handler(suf, ch), 320)
            eff, lock = self._eff_scale(cur)
            stx = self._text(u"1/%d%s" % (eff, u" !" if (lock and not self._tpl_copy()) else u""),
                             ORANGE if (lock and not self._tpl_copy()) else GREY, wrap=False,
                             margin=Thickness(4, 3, 0, 0))
            if lock and not self._tpl_copy():
                stx.ToolTip = self.t("scale_warn") % (lock, sc, sc)
            if not self.view_on.get(suf):
                lab.Foreground = GREY
            elif cur not in ch:                          # no template, or one this model doesn't have
                lab.Foreground = RED
                cb.ToolTip = (u"%s: %s" % (self.t("missing"), cur)) if cur else self.t("tpl_ask") % suf
            b.Children.Add(self._row(cbx, lab, cb, stx))
        cx = CheckBox()
        cx.Content = self.t("tpl_copy")
        cx.ToolTip = self.t("tpl_copy_tip")
        cx.IsChecked = self._tpl_copy()
        cx.Margin = Thickness(0, 4, 0, 4)
        cx.Click += self.on_tpl_copy
        b.Children.Add(cx)
        # 2026-11-17 Dàn trang hoàn thiện's 'Trim grids to the border' (kept in the preset, off unless ticked)
        cg = CheckBox()
        cg.Content = self.t("trim_grids")
        cg.ToolTip = self.t("trim_grids_tip")
        cg.IsChecked = self._flag("trim_grids", False)
        cg.Margin = Thickness(0, 0, 0, 4)
        cg.Click += self._flag_handler("trim_grids")
        b.Children.Add(cg)
        # 3 · Sheet
        b.Children.Add(self._section(self.t("sheet")))
        tbs = self._titleblocks()
        cur_tb = self._tb_label()
        ti = -1
        for i in range(len(tbs)):
            if tbs[i] == cur_tb or tbs[i].split(u" : ")[0] == cur_tb.split(u" : ")[0]:
                ti = i
        self.cb_tb3 = self._combo(tbs, ti, self.on_tb3, 300)
        self.cb_sc = self._combo([u"1/%d" % s for s in SCALES], SCALES.index(sc) if sc in SCALES else -1,
                                 self.on_scale, 90)
        tb_lab = self._label(self.t("tb"), 110)
        if ti < 0:                                       # the preset's title block isn't in this model
            tb_lab.Foreground = RED
            self.cb_tb3.ToolTip = u"%s: %s" % (self.t("missing"), cur_tb)
        b.Children.Add(self._row(tb_lab, self.cb_tb3, self._label(self.t("scale"), 80), self.cb_sc))
        self._keyplan_row(b)
        if self.kp_mode != "none":
            # 2026-11-17 Dàn trang hoàn thiện's 'Each sheet: its level's keyplan' (on unless the preset says no)
            ck = CheckBox()
            ck.Content = self.t("kp_by_level")
            ck.ToolTip = self.t("kp_by_level_tip")
            ck.IsChecked = self._flag("kp_by_level", True)
            ck.Margin = Thickness(110, 0, 0, 4)
            ck.Click += self._flag_handler("kp_by_level")
            b.Children.Add(ck)
        # numbers
        wp = WrapPanel()
        wp.Children.Add(self._label(self.t("sheet_no"), 110))
        wp.Children.Add(self._chip(self.t("iso"), self.iso, self.on_iso, tip=self.t("iso_tip")))
        if not self.iso:
            self.tx_num = TextBox()
            self.tx_num.Width = 150
            self.tx_num.Text = self.first_number
            self.tx_num.TextChanged += self.on_num
            wp.Children.Add(self.tx_num)
        b.Children.Add(wp)
        if not self.iso:
            import av_dan_trang as core
            self.cb_gd = self._edit_combo(core.sheet_param_values(self.doc, core.SHEET_PARAMS[0]), self.gd, self.on_gd,
                                          200)
            self.cb_tm = self._edit_combo(core.sheet_param_values(self.doc, core.SHEET_PARAMS[1]), self.tm, self.on_tm,
                                          200)
            b.Children.Add(self._row(self._label(core.SHEET_PARAMS[0], 140), self.cb_gd))
            b.Children.Add(self._row(self._label(core.SHEET_PARAMS[1], 140), self.cb_tm))
        # name
        if self.kind == "room" and self._multi():
            self.tx_sname = TextBox()
            self.tx_sname.Width = 300
            self.tx_sname.Text = self.edit.get("sheet_name") or DT.room_name_base(self._p())
            self.tx_sname.TextChanged += self.on_sname
            b.Children.Add(self._row(self._label(self.t("sheet_name"), 110), self.tx_sname,
                                     self._text(u"  + " + (u"tầng (1/2…)" if self.lang == "vi" else u"level (1/2…)"),
                                                GREY, wrap=False)))
        else:
            self.tx_code = TextBox()
            self.tx_code.Width = 100
            self.tx_code.Text = self.code if self.code is not None else self._code_default()
            self.tx_code.TextChanged += self.on_code
            b.Children.Add(self._row(self._label(self.t("code"), 110), self.tx_code))
        if self.kind != "room" and self._multi():
            wp = WrapPanel()
            wp.Children.Add(self._label(self.t("per_sheet"), 110))
            for val in ("auto", "1", "2", "3"):
                wp.Children.Add(self._chip(self.t("auto") if val == "auto" else val, self.per_sheet == val,
                                           self._per_handler(val)))
            b.Children.Add(wp)
        # legends (multi-pick, folded list) + margin
        lgs = self._model_legends()
        sel = self._legends_now()
        head = self._row(self._label(self.t("legends"), 110))
        if not lgs:
            head.Children.Add(self._text(self.t("no_lg"), GREY, wrap=False))
        else:
            head.Children.Add(self._chip(u"%s  ▾" % (self.t("n_sel") % len(sel)), getattr(self, "lg_open", False),
                                         self.on_lg_open, tip=u"\n".join(sel) or self.t("pick_lg")))
        self.tx_margin = TextBox()
        self.tx_margin.Width = 60
        m = self._margin()
        self.tx_margin.Text = (u"%g" % m) if m is not None else u""
        self.tx_margin.ToolTip = self.t("margin_tip")
        self.tx_margin.TextChanged += self.on_margin
        head.Children.Add(self._label(self.t("margin"), 90))
        head.Children.Add(self.tx_margin)
        b.Children.Add(head)
        if lgs and getattr(self, "lg_open", False):
            for n in lgs:
                cbx = CheckBox()
                cbx.Content = n
                cbx.IsChecked = n in sel
                cbx.Margin = Thickness(116, 1, 0, 1)
                cbx.Click += self._lg_handler(n)
                b.Children.Add(cbx)
        # title block ticks / author (folded under the title block, rarely changed)
        yes, txt = DT.titleblock_params(self.doc, self._tb_full_label())
        self._tb_yes = yes
        if yes:
            wp = WrapPanel()
            wp.Children.Add(self._label(self.t("tb_ticks"), 110))
            for name in yes:
                wp.Children.Add(self._chip(name, name in self.tb_ticks, self._tb_handler(name)))
            b.Children.Add(wp)
        self._tb_txt = [u""] + txt
        ai = self._tb_txt.index(self.author_param) if self.author_param in self._tb_txt else 0
        self.cb_author = self._combo([u"-"] + txt, ai, self.on_author_param, 200)
        self.cb_author.ToolTip = self.t("author_tip")
        self.tx_author = TextBox()
        self.tx_author.Width = 160
        self.tx_author.Text = self.author_value
        self.tx_author.TextChanged += self.on_author_value
        b.Children.Add(self._row(self._label(self.t("author"), 110), self.cb_author, self.tx_author))
        # 4 · Steps after the sheet
        b.Children.Add(self._section(self.t("steps_after")))
        wp = WrapPanel()
        modes = self._rf_modes()
        wp.Children.Add(self._chip(self.t("st_rf"), self.rf_on and bool(modes), self.on_rf_toggle, enabled=bool(modes)))
        wp.Children.Add(self._chip(self.t("st_annot"), self.annot_on, self.on_annot))
        wp.Children.Add(self._chip(self.t("st_legend"), self.legend_on and self.annot_on, self.on_legend_on,
                                   enabled=self.annot_on))
        wp.Children.Add(self._chip(self.t("st_tidy"), self.tidy_on, self.on_tidy))
        if self.tidy_on:
            wp.Children.Add(self._chip(self.t("tidy_ask"), self.tidy_ask, self.on_tidy_ask, tip=self.t("tidy_ask_tip")))
        b.Children.Add(wp)

    def _keyplan_row(self, b):
        """Keyplan: as the preset / none / an existing one / make new (name + from)."""
        import av_dan_trang as core
        p = self._p()
        room = self.kind == "room" and self._multi()
        kps = self._keyplans()
        opts = [self.t("kp_keep") + u" (%s)" % (p.get("wz_keyplan") or (u"-" if not p.get("loc_on") else
                                                                       self.t("kp_none"))),
                self.t("kp_none")] + [self._kp_label(n) for n in kps] + [self.t("kp_new")]
        keys = ["keep", "none"] + kps + ["new"]
        if self.mode == "custom" or room or not (p.get("loc_on") and p.get("wz_loc_kind") == "keyplan"):
            opts, keys = opts[1:], keys[1:]
            if self.kp_mode == "keep":
                # a Keyplan-tool keyplan, else a legend named like one (never any legend), else make one
                likely = [n for n in kps if n not in getattr(self, "_kp_premade", ()) or core.looks_like_keyplan(n)]
                self.kp_mode = (likely[0] if likely else "new") if (self.mode == "custom" or room) else "none"
        if self.kp_mode == "new" and not self.kp_name:
            self.kp_name = u"KEYPLAN %s" % (self.lv_from or u"")
        idx = keys.index(self.kp_mode) if self.kp_mode in keys else 0
        self._kp_keys = keys
        self.cb_kp = self._combo(opts, idx, self.on_kp, 200 if self.kp_mode == "new" else 300)
        row = self._row(self._label(self.t("kp"), 110), self.cb_kp)
        if self.kp_mode == "new":
            self.tx_kp = TextBox()
            self.tx_kp.Width = 140
            self.tx_kp.Text = self.kp_name
            self.tx_kp.TextChanged += self.on_kp_name
            links = [u""] + self._links()
            li = links.index(self.kp_link) if self.kp_link in links else 0
            self._link_keys = links
            self.cb_link = self._combo([self.t("host")] + links[1:], li, self.on_kp_link, 120)
            row.Children.Add(self.tx_kp)
            row.Children.Add(self._label(self.t("kp_link"), 30))
            row.Children.Add(self.cb_link)
        b.Children.Add(row)
        if self.kp_mode not in ("none",) and not core.list_legends(self.doc):
            b.Children.Add(self._text(self.t("no_legend"), RED))

    def _model_legends(self):
        """The model's legend views that are not keyplans (those are picked in the Keyplan row)."""
        if not hasattr(self, "_mlg"):
            import av_dan_trang as core
            kps = set(self._keyplans())
            self._mlg = [n for n in core.list_legends(self.doc) if n not in kps]
        return self._mlg

    def _settings_advanced(self, b):
        """Advanced (sketch dan_trang_advanced_tab): per plan its view type and Auto annotate items; naming."""
        import av_dan_trang as core
        rows = [r for r in self._recipe() if self.view_on.get(r[0])]
        names = [r[0] for r in rows] + [u"§naming"]
        if self.adv_sel not in names:
            self.adv_sel = names[0]
        wp = WrapPanel()
        for n in names:
            wp.Children.Add(self._chip(self.t("adv_naming") if n == u"§naming" else n, n == self.adv_sel,
                                       self._adv_handler(n)))
        b.Children.Add(wp)
        if self.adv_sel == u"§naming":
            b.Children.Add(self._section(self.t("name_pat")))
            self.tx_pat = TextBox()
            self.tx_pat.Width = 360
            self.tx_pat.Text = self.edit.get("name_pattern") or u""
            self.tx_pat.ToolTip = self.t("name_tip")
            self.tx_pat.TextChanged += self.on_pattern
            b.Children.Add(self.tx_pat)
            b.Children.Add(self._text(self.t("name_tip"), GREY))
            ex = self._name_example()
            if ex:
                b.Children.Add(self._text(self.t("name_ex") % ex, BLUE))
            return
        r = [x for x in rows if x[0] == self.adv_sel][0]
        b.Children.Add(self._section(r[0]))
        vts = core.list_view_family_types(self.doc, "ceiling" if r[2] == "ceiling" else "plan")
        cur = r[3] or u""
        opts = [self.t("tpl_choose")] + vts
        self.cb_vt = self._combo(opts, (1 + vts.index(cur)) if cur in vts else 0, self._vt_handler(r[0], vts), 300)
        b.Children.Add(self._row(self._label(self.t("vt"), 110), self.cb_vt))
        kind = DT.plan_kind_of_text(r[0])
        items = self._ann_items(kind)
        if items is None:
            return
        b.Children.Add(self._section(self.t("ann")))
        import av_auto_annotate_wizard as AW
        allk = list(AW.PRESET_ITEMS.get(kind) or [])
        wp = WrapPanel()
        for k in allk:
            if k == "t_legend":
                continue                        # the material legend is the step chip on Settings
            wp.Children.Add(self._chip(self.t("i_" + k), k in items, self._ann_handler(kind, k)))
        b.Children.Add(wp)

    def _ann_items(self, kind):
        """Auto annotate item keys for a plan kind (the user's picks, else Auto annotate's own table)."""
        import av_auto_annotate_wizard as AW
        if kind not in AW.PRESET_ITEMS:
            return None
        ann = self.edit.get("ann") or {}
        if kind in ann:
            return list(ann[kind])
        return list(AW.PRESET_ITEMS[kind])

    def _name_example(self):
        pat = self.edit.get("name_pattern") or u""
        if not pat:
            return u""
        rows = [r for r in self._recipe() if self.view_on.get(r[0])]
        c = self._callout()
        co = c["name"] if c else (self.groups[0].get("name") if self.groups else u"LT01")
        return DT.view_name_from(pat, rows[0][0] if rows else u"TƯỜNG, SÀN", co, self.lv_from or u"TẦNG 1")

    # ------------------------------------------------------------------ v3 step 3: Preview
    def _page_preview(self):
        self._page4()
        b = self.body
        # room finishes: folded box (open it to see / change the rooms of each level)
        modes = self._rf_modes()
        if self.rf_on and modes:
            plan = self._make_plan(light=True)
            n = 0
            for v in (self._make_plan().get("rf_picks") or {}).values():
                n += len(v)
            head = self._chip(u"%s  %s" % (self.t("rf_box") % n, u"▴" if self.rf_open else u"▾"), self.rf_open,
                              self.on_rf_open)
            head.Margin = Thickness(0, 10, 0, 6)
            b.Children.Add(head)
            if self.rf_open:
                self._page3()
        b.Children.Add(self._text(self.t("run_note"), GREY, margin=Thickness(0, 10, 0, 0)))

    def _name_box(self, b, start):
        self.tx_pname = TextBox()
        self.tx_pname.Width = 240
        self.tx_pname.Text = start or u""
        b.Children.Add(self._row(self._label(self.t("name_new"), 120), self.tx_pname,
                                 self._button(self.t("ok"), self.on_name_ok)))

    def _custom_settings(self):
        """Custom: title block + one row per plan (tick, template). Kept for the next Custom run."""
        b = self.body
        b.Children.Add(self._section(self.t("tb")))
        tbs = self._titleblocks()
        self.cb_ctb = self._combo(tbs, tbs.index(self.c_tb) if self.c_tb in tbs else -1, self.on_ctb, 420)
        b.Children.Add(self.cb_ctb)
        b.Children.Add(self._section(self.t("views")))
        tpls = [u"-"] + self._plan_templates()
        for suf, vk in self.CUSTOM_PLANS:
            cbx = CheckBox()
            cbx.IsChecked = bool(self.view_on.get(suf))
            cbx.Margin = Thickness(0, 3, 6, 0)
            cbx.Click += self._cplan_handler(suf)
            lab = self._text(suf, wrap=False, margin=Thickness(0, 3, 6, 0))
            lab.Width = 110
            cur = (self.c_rows.get(suf) or {}).get("tpl") or u"-"
            cb = self._combo(tpls, tpls.index(cur) if cur in tpls else 0, self._ctpl_handler(suf, tpls), 320)
            b.Children.Add(self._row(cbx, lab, cb))
        b.Children.Add(self._text(self.t("c_note"), GREY))
        bad = [x for x in self._check() if x[0] != "ok"]
        for st, what, detail in bad:
            b.Children.Add(self._text(u"%s  %s: %s" % ({"warn": u"!", "bad": u"✕"}[st], CHECK_WORDS.get(what, what),
                                                       detail), STATUS_BRUSH[st]))

    @safe
    def on_ctb(self, s, e):
        if self._building:
            return
        tbs = self._titleblocks()
        i = self.cb_ctb.SelectedIndex
        if 0 <= i < len(tbs):
            self.c_tb = tbs[i]
            self.jobs_res = None
        self._refresh()

    def _cplan_handler(self, suf):
        @safe
        def h(s, e):
            self.view_on[suf] = bool(s.IsChecked)
            self.c_rows.setdefault(suf, {})["on"] = bool(s.IsChecked)
            self.jobs_res = None
            self._refresh()
        return h

    def _ctpl_handler(self, suf, tpls):
        @safe
        def h(s, e):
            if self._building:
                return
            i = s.SelectedIndex
            if 0 <= i < len(tpls):
                self.c_rows.setdefault(suf, {})["tpl"] = u"" if i == 0 else tpls[i]
                self.c_rows[suf]["on"] = bool(self.view_on.get(suf))
                self.jobs_res = None
                self._refresh()
        return h

    def _mode_set(self, md):
        @safe
        def h(s, e):
            if md == self.mode:
                return
            self.mode = md
            if md == "preset" and self.kind == "apt":
                self.kind = "lift"
            if md == "preset":
                want = self.rem("preset", u"")
                self.preset = want if want in self.presets else (self.preset_names[0] if self.preset_names
                                                                  else u"")
                self.kp_mode = "keep"
                self._apply_preset()
            if md == "custom":
                self._enter_custom()
                v, lname = self._active_plan()
                if lname:
                    self.lv_from = self.lv_to = lname
            self.jobs_res = None
            self._refresh()
        return h

    # v2 step 2: where. Preset = levels + callout tool groups; Custom = the open plan's level
    def _page_where(self):
        if self.mode == "custom":
            return self._page_custom()
        b = self.body
        names = [l["name"] for l in self.levels]
        fi = names.index(self.lv_from) if self.lv_from in names else -1
        ti = names.index(self.lv_to) if self.lv_to in names else -1
        self.cb_from = self._combo(names, fi, self.on_from, 150)
        self.cb_to = self._combo(names, ti, self.on_to, 150)
        b.Children.Add(self._section(self.t("levels")))
        b.Children.Add(self._row(self.cb_from, self._label(self.t("to"), 30), self.cb_to))
        btn = self._button(self.t("find_lv"), self.on_find_levels)
        btn.ToolTip = self.t("find_lv_tip")
        btn.HorizontalAlignment = HorizontalAlignment.Left
        btn.Margin = Thickness(0, 0, 0, 6)
        b.Children.Add(btn)
        b.Children.Add(self._section(self.t("found")))
        if not self.groups:
            b.Children.Add(self._text(self.t("grp_none"), GREY))
        for i in range(len(self.groups)):
            g = self.groups[i]
            cbx = CheckBox()
            cbx.IsChecked = bool(self.group_on.get(i))
            cbx.Margin = Thickness(0, 3, 6, 0)
            cbx.Click += self._group_handler(i)
            how = self.t("grp_reuse") % g.get("reuse_name") if g.get("reuse_id") else self.t("grp_new")
            lab = self._text(u"%s  ·  %s  ·  %s" % (g.get("name") or u"?", self.t("grp_n") % len(g.get("levels") or []),
                                                    how), wrap=False, margin=Thickness(0, 3, 6, 0))
            if g.get("why"):
                lab.ToolTip = u", ".join([u"%s" % w for w in g["why"]])
            b.Children.Add(self._row(cbx, lab))
        self._views_section()

    def _page_custom(self):
        b = self.body
        v, lname = self._active_plan()
        if v is None:
            b.Children.Add(self._text(self.t("no_plan"), RED))
            return
        self.lv_from = self.lv_to = lname
        b.Children.Add(self._text(self.t("open_plan") % (u"%s  [%s]" % (v.Name, lname)), bold=True))
        b.Children.Add(self._section(self.t("pick_co")))
        cs = [c for c in self._callouts(any_kind=True) if c.get("level") == lname]
        labels, idx = [], -1
        for i in range(len(cs)):
            labels.append(cs[i]["name"])
            if cs[i]["id"] == self.callout_id and not self.new_mode:
                idx = i
        self._custom_cos = cs
        self.cb_callout = self._combo(labels, idx, self.on_custom_callout, 420)
        b.Children.Add(self.cb_callout)
        btn = self._button(self.t("draw"), self.on_draw)
        btn.ToolTip = self.t("draw_tip")
        btn.HorizontalAlignment = HorizontalAlignment.Left
        btn.Margin = Thickness(0, 0, 0, 6)
        b.Children.Add(btn)
        if self.new_mode and 0 <= self.item_idx < len(self.items):
            b.Children.Add(self._text(self.t("drawn") % self.items[self.item_idx].get("name"), BLUE))

    def _views_section(self):
        b = self.body
        b.Children.Add(self._section(self.t("views")))
        wp2 = WrapPanel()
        for r in DT.recipe_rows(self._p(), all_rows=True):
            wp2.Children.Add(self._chip(r[0], bool(self.view_on.get(r[0])), self._view_handler(r[0])))
        b.Children.Add(wp2)
        # preset rows with no view template: ask (user 2026-11-11)
        for r in DT.recipe_rows(self._p(), all_rows=True):
            if r[1] or r[2] not in ("plan", "ceiling") or not self.view_on.get(r[0]):
                continue
            ch = self._tpl_choices(r[0])
            cur = (getattr(self, "tpl_pick", None) or {}).get(r[0]) or u""
            lab = self._text(self.t("tpl_ask") % r[0], ORANGE if cur else RED, wrap=False,
                             margin=Thickness(0, 3, 6, 0))
            cb = self._combo(ch, ch.index(cur) if cur in ch else 0, self._tpl_pick_handler(r[0], ch), 300)
            b.Children.Add(self._row(lab, cb))

    def _group_handler(self, i):
        @safe
        def h(s, e):
            self.group_on[i] = bool(s.IsChecked)
            self.jobs_res = None
            self._live()
        return h

    @safe
    def on_find_levels(self, s, e):
        self._status(self.t("busy"))
        notes = self._find_groups() or []
        self._refresh()
        self._status(u"; ".join(notes) if notes else u"%d" % len(self.groups))

    @safe
    def on_custom_callout(self, s, e):
        if self._building:
            return
        i = self.cb_callout.SelectedIndex
        cs = getattr(self, "_custom_cos", [])
        if 0 <= i < len(cs):
            self.callout_id = cs[i]["id"]
            self.new_mode = False
            self.items = []
            self.item_idx = -1
            self.jobs_res = None
        self._refresh()

    @safe
    def on_draw(self, s, e):
        """Close; script.py lets the user drag a rectangle, then opens the window again (export_state)."""
        self.choice = "draw"
        self.Close()

    def _page1(self):
        b = self.body
        b.Children.Add(self._section(self.t("kind")))
        wp = WrapPanel()
        for k in DT.KIND_KEYS:
            wp.Children.Add(self._chip(self.t(k), self.kind == k, self._kind_handler(k)))
        b.Children.Add(wp)
        b.Children.Add(self._section(self.t("which")))
        cs = self._callouts()
        labels = []
        idx = -1
        for i in range(len(cs)):
            c = cs[i]
            lab = c["name"]
            if c.get("on_sheets"):
                lab += u"   (" + self.t("on_sheets") % u", ".join(c["on_sheets"][:3]) + u")"
            labels.append(lab)
            if c["id"] == self.callout_id and not self.new_mode:
                idx = i
        if self.kind != "apt":
            labels.append(self.t("new_co"))
            if self.new_mode:
                idx = len(labels) - 1
        self.cb_callout = self._combo(labels, idx, self.on_callout, 480)
        b.Children.Add(self.cb_callout)
        if self.new_mode:
            plans = self._floor_plans()
            pidx = -1
            for i in range(len(plans)):
                if plans[i][0] == self.parent_id:
                    pidx = i
            self.cb_parent = self._combo([p[1] for p in plans], pidx, self.on_parent, 360)
            b.Children.Add(self._row(self._label(self.t("parent")), self.cb_parent,
                                     self._button(self.t("find"), self.on_find)))
            if self.items:
                self.cb_item = self._combo([u"%s  (%s)" % (it.get("name") or u"?", it.get("kind")) for it in
                                            self.items], self.item_idx, self.on_item, 360)
                b.Children.Add(self._row(self._label(self.t("found")), self.cb_item))
        names = [l["name"] for l in self.levels]
        fi = names.index(self.lv_from) if self.lv_from in names else -1
        ti = names.index(self.lv_to) if self.lv_to in names else -1
        self.cb_from = self._combo(names, fi, self.on_from, 150)
        self.cb_to = self._combo(names, ti, self.on_to, 150)
        b.Children.Add(self._section(self.t("levels")))
        b.Children.Add(self._row(self.cb_from, self._label(self.t("to"), 30), self.cb_to))
        b.Children.Add(self._section(self.t("views")))
        wp2 = WrapPanel()
        for r in DT.recipe_rows(self._p(), all_rows=True):
            wp2.Children.Add(self._chip(r[0], bool(self.view_on.get(r[0])), self._view_handler(r[0])))
        b.Children.Add(wp2)

    def _floor_plans(self):
        from pyrevit import DB
        out = []
        for v in DB.FilteredElementCollector(self.doc).OfClass(DB.ViewPlan):
            if v.IsTemplate or v.IsCallout or v.ViewType != DB.ViewType.FloorPlan or v.GenLevel is None:
                continue
            out.append((DT.iv(v.Id), u"%s  [%s]" % (v.Name, v.GenLevel.Name), v.GenLevel.ProjectElevation))
        out.sort(key=lambda x: (x[2], x[1]))
        return out

    def _page2(self):
        b = self.body
        b.Children.Add(self._section(self.t("check")))     # v2: preset picked on step 1; check shown again
        rows = self._check()
        self._check_ui(b, all_rows=False)
        if self.offer is None:
            if self.kind not in self._offers:      # reads every sheet: once per kind
                self._offers[self.kind] = DT.offer_from_sheets(self.doc, self.kind, self.kind_of) or {}
            self.offer = self._offers[self.kind]
        if self.offer.get("sheets"):
            sh = self.offer["sheets"]
            label = u"%s–%s" % (sh[0], sh[-1]) if len(sh) > 1 else sh[0]
            b.Children.Add(self._chip(self.t("use_offer") % label, self.offer_used, self.on_offer,
                                      tip=u"%s\n%s" % (self.offer.get("titleblock"), u"\n".join(
                                          [u"%s: %s / %s" % (k, v[0], v[1]) for k, v in
                                           self.offer.get("rows", {}).items() if v]))))
        elif [r for r in rows if r[0] != "ok"]:
            b.Children.Add(self._text(self.t("offer_none"), ORANGE))
        # keyplan
        p = self._p()
        room = self.kind == "room" and self._multi()
        if self.mode == "custom" or room or (p.get("loc_on") and p.get("wz_loc_kind") == "keyplan"):
            import av_dan_trang as core
            b.Children.Add(self._section(self.t("kp")))
            kps = self._keyplans()
            opts = [self.t("kp_keep") + u" (%s)" % (p.get("wz_keyplan") or u"-"), self.t("kp_none")] + kps + \
                [self.t("kp_new")]
            keys = ["keep", "none"] + kps + ["new"]
            if self.mode == "custom" or room:   # no preset keyplan to keep
                opts, keys = opts[1:], keys[1:]
                if self.kp_mode == "keep":
                    self.kp_mode = kps[0] if kps else "new"
                    if self.kp_mode == "new" and not self.kp_name:
                        self.kp_name = u"KEYPLAN %s" % (self.lv_from or u"")
            if not core.list_legends(self.doc):
                # Revit can't make the first legend view: the keyplan and the material legend both need one
                b.Children.Add(self._text(self.t("no_legend"), RED))
            idx = keys.index(self.kp_mode) if self.kp_mode in keys else 0
            self._kp_keys = keys
            self.cb_kp = self._combo(opts, idx, self.on_kp, 360)
            b.Children.Add(self.cb_kp)
            if self.kp_mode == "new":
                self.tx_kp = TextBox()
                self.tx_kp.Width = 220
                self.tx_kp.Text = self.kp_name
                self.tx_kp.TextChanged += self.on_kp_name
                links = [u""] + self._links()
                li = links.index(self.kp_link) if self.kp_link in links else 0
                self._link_keys = links
                self.cb_link = self._combo([self.t("host")] + links[1:], li, self.on_kp_link, 220)
                b.Children.Add(self._row(self.tx_kp, self._label(self.t("kp_link"), 30), self.cb_link))
        # numbers and names (03_build_jobs: ISO numbers, or own numbers from the first one)
        import av_dan_trang as core
        b.Children.Add(self._section(self.t("names")))
        wp = WrapPanel()
        wp.Children.Add(self._chip(self.t("iso"), self.iso, self.on_iso, tip=self.t("iso_tip")))
        b.Children.Add(wp)
        if not self.iso:
            self.tx_num = TextBox()
            self.tx_num.Width = 160
            self.tx_num.Text = self.first_number
            self.tx_num.TextChanged += self.on_num
            b.Children.Add(self._row(self._label(self.t("numbers"), 140), self.tx_num))
            self.cb_gd = self._edit_combo(core.sheet_param_values(self.doc, core.SHEET_PARAMS[0]), self.gd,
                                          self.on_gd)
            self.cb_tm = self._edit_combo(core.sheet_param_values(self.doc, core.SHEET_PARAMS[1]), self.tm,
                                          self.on_tm)
            b.Children.Add(self._row(self._label(core.SHEET_PARAMS[0], 140), self.cb_gd))
            b.Children.Add(self._row(self._label(core.SHEET_PARAMS[1], 140), self.cb_tm))
        self.tx_code = TextBox()
        self.tx_code.Width = 100
        self.tx_code.Text = self.code if self.code is not None else self._code_default()
        self.tx_code.TextChanged += self.on_code
        b.Children.Add(self._row(self._label(self.t("code"), 140), self.tx_code))
        wp = WrapPanel()
        wp.Children.Add(self._label(self.t("per_sheet"), 140))
        for val in ("auto", "1", "2", "3"):
            wp.Children.Add(self._chip(self.t("auto") if val == "auto" else val, self.per_sheet == val,
                                       self._per_handler(val)))
        b.Children.Add(wp)
        # title block
        b.Children.Add(self._section(self.t("tb") + u"  ·  " + self._tb_label()))
        yes, txt = DT.titleblock_params(self.doc, self._tb_full_label())
        self._tb_yes = yes
        if yes:
            b.Children.Add(self._text(self.t("tb_ticks"), GREY))
            wp = WrapPanel()
            for name in yes:
                wp.Children.Add(self._chip(name, name in self.tb_ticks, self._tb_handler(name)))
            b.Children.Add(wp)
        self._tb_txt = [u""] + txt
        ai = self._tb_txt.index(self.author_param) if self.author_param in self._tb_txt else 0
        self.cb_author = self._combo([u"-"] + txt, ai, self.on_author_param, 200)
        self.cb_author.ToolTip = self.t("author_tip")
        self.tx_author = TextBox()
        self.tx_author.Width = 200
        self.tx_author.Text = self.author_value
        self.tx_author.TextChanged += self.on_author_value
        b.Children.Add(self._row(self._label(self.t("author"), 120), self.cb_author, self.tx_author))

    def _links(self):
        from pyrevit import DB
        out = []
        for li in DB.FilteredElementCollector(self.doc).OfClass(DB.RevitLinkInstance):
            try:
                ld = li.GetLinkDocument()
                if ld is not None and ld.Title not in out:
                    out.append(ld.Title)
            except Exception:
                continue
        out.sort()
        return out

    def _page3(self):
        b = self.body
        modes = self._rf_modes()
        b.Children.Add(self._chip(self.t("rf"), self.rf_on and bool(modes), self.on_rf_toggle,
                                  enabled=bool(modes)))
        if not modes or not self.rf_on:
            return
        if self.rf_mode not in modes:
            self.rf_mode = modes[0]
        if self.kind == "room" and self._multi():
            # Phòng kỹ thuật: every unfinished room in each room's callout, the model's most used type and
            # height; these fields are used only when the model has no height for any type (G19 2026-11-13)
            b.Children.Add(self._text(self.t("room_rf"), GREY))
            if not hasattr(self, "room_h") or self.room_h is None:
                self.room_h = {}
            for md in modes:
                tx = TextBox()
                tx.Width = 70
                tx.Text = self.room_h.get(md, u"")
                tx.TextChanged += self._room_h_handler(md)
                b.Children.Add(self._row(self._label(self.t("ceil" if md == "ceiling" else "floor"), 120), tx,
                                         self._text(self.t("room_h"), GREY, wrap=False)))
            return
        wp = WrapPanel()
        for md in modes:
            wp.Children.Add(self._chip(self.t("ceil" if md == "ceiling" else "floor"), self.rf_mode == md,
                                       self._mode_handler(md)))
        b.Children.Add(wp)
        btn = self._button(self.t("scan"), self.on_scan)
        btn.ToolTip = self.t("scan_tip")
        btn.HorizontalAlignment = HorizontalAlignment.Left
        btn.Margin = Thickness(0, 0, 0, 6)
        b.Children.Add(btn)
        b.Children.Add(self._text(self.t("rf_skip"), GREY))
        self._scan_all()                        # 2026-11-11: no Scan press needed
        lvls = self._job_levels()
        names, best, mdef = self._choices(self.rf_mode)
        shown = 0
        for lid, lname, cid in lvls:
            if not cid:
                b.Children.Add(self._text(self.t("later") % lname, ORANGE))
                continue
            sc = self.scans.get(lid)
            b.Children.Add(self._section(lname))
            if sc is None:
                b.Children.Add(self._text(self.t("not_scanned"), GREY))
                continue
            if sc.get("error"):
                b.Children.Add(self._text(sc["error"], RED))
                continue
            for k in range(len(sc["rows"])):
                r = sc["rows"][k]
                if shown >= 60 and not self.show_all:
                    break
                shown += 1
                pk = self._pick(self.rf_mode, lid, r)
                cbx = CheckBox()
                cbx.IsChecked = bool(pk["on"])
                cbx.Margin = Thickness(0, 3, 6, 0)
                cbx.Click += self._pick_handler(self.rf_mode, lid, r["key"])
                lab = self._text(u"%d  %s %s  %.1f m²" % (k + 1, r.get("number") or u"", r.get("name") or u"",
                                                         r.get("area_m2") or 0), wrap=False,
                                 margin=Thickness(0, 3, 6, 0))
                lab.Width = 210
                if r.get("status") != "none":
                    lab.Foreground = GREY
                if self._too_big(lid, r):
                    lab.Foreground = ORANGE
                    lab.ToolTip = self.t("too_big")
                ti = names.index(pk["type"]) if pk["type"] in names else -1
                cbt = self._combo(names, ti, self._type_handler(self.rf_mode, lid, r["key"]), 170)
                tx = TextBox()
                tx.Width = 60
                tx.Text = pk["height"]
                tx.TextChanged += self._h_handler(self.rf_mode, lid, r["key"])
                b.Children.Add(self._row(cbx, lab, cbt, tx, self._text(self.t("height"), GREY, wrap=False)))
            if lid == self.map_level or not self.map_level:
                self.map_level = lid

    def _page4(self):
        b = self.body
        plan = self._make_plan()
        b.Children.Add(self._section(self.t("s3")))
        if self._multi():
            b.Children.Add(self._text(self.t("sum_groups") % len(self._on_groups()), bold=True))
            for g in self._on_groups():
                how = self.t("grp_reuse") % g.get("reuse_name") if g.get("reuse_id") else self.t("grp_new")
                lv = g.get("levels") or []
                b.Children.Add(self._text(u"▭ %s  ·  %s → %s  ·  %s" % (g.get("name"), lv[0] if lv else u"-",
                                                                     lv[-1] if lv else u"-", how), BLUE))
        elif self.new_mode and self.items and self.item_idx >= 0:
            it = self.items[self.item_idx]
            b.Children.Add(self._text(self.t("sum_new") % (it.get("name"), self._parent_name())))
        else:
            c = self._callout()
            b.Children.Add(self._text(self.t("sum_co") % (c["name"] if c else u"-")))
        if plan.get("keyplan_new"):
            b.Children.Add(self._text(self.t("sum_kp") % plan["keyplan_new"]["name"]))
        jr = self.jobs_res or {}
        # 2026-11-17 (user): which levels the tool suggests drawing, before the sheet list
        sugg = list(jr.get("suggests") or [])
        if jr.get("suggest"):
            sugg.insert(0, (None, jr["suggest"]))
        sugg_en = set()
        for gname, sg in sugg:
            txt = sg.get(self.lang) or sg.get("en") or u""
            sugg_en.add((sg.get("en") or u"").replace(u"\n", u": ", 1))
            if txt:
                head, _, rest = txt.partition(u"\n")
                b.Children.Add(self._text((u"%s: " % gname if gname else u"") + head, bold=True,
                                          margin=Thickness(0, 6, 0, 1)))
                if rest:
                    b.Children.Add(self._text(rest, BLUE, margin=Thickness(0, 0, 0, 6)))
        for s in jr.get("sheets") or []:
            b.Children.Add(self._text(u"■ %s  %s  (%d)" % (s["number"], s["name"], s["views"]), BLUE))
            ft, fc = self._fit_text(s)
            b.Children.Add(self._text(u"     " + ft, fc, margin=Thickness(0, 0, 0, 1)))
            for d in s.get("levels") or []:
                b.Children.Add(self._text(u"     " + d, GREY, margin=Thickness(0, 0, 0, 1)))
        self._paper_box(b)                      # 2026-11-17: little of the paper used -> 'Use 1:xx'
        # v3: the step chips (finishes, dims + tags, legend, Sắp xếp trang) live on Settings; listed here
        steps = []
        if plan.get("rf_on"):
            steps.append(self.t("st_rf"))
        if self.annot_on:
            steps.append(self.t("st_annot"))
            if self.legend_on:
                steps.append(self.t("st_legend"))
        if self.tidy_on:
            steps.append(self.t("st_tidy"))
        b.Children.Add(self._text(u"→ " + u" · ".join(steps or [u"-"]), BLUE, margin=Thickness(0, 8, 0, 4)))
        if self.annot_on:                       # 2026-11-17: G19 has no floor / ceiling tag family
            miss = DT.missing_tag_types(self.doc, self._rf_modes())
            if miss:
                b.Children.Add(self._text(self.t("tags_missing") % u", ".join([self.t("tag_" + m) for m in miss]),
                                          ORANGE, bold=True))
        s, nv = DT.estimate_s(plan)
        b.Children.Add(self._text(self.t("est") % max(1, int(round(s / 60.0))), bold=True))
        b.Children.Add(self._text(self.t("undo"), GREY))
        for n in jr.get("notes") or []:
            if n in sugg_en:                    # already shown at the top
                continue
            b.Children.Add(self._text(u"· " + n, GREY))

    def _fit_text(self, s):
        """2026-11-11: (text, colour) of a planned sheet's fit with the annotation margin (from 03_build_jobs).
        2026-11-17: + how much of the paper the plans cover."""
        f = s.get("fit") or {}
        m = f.get("margin_mm")
        used = (u"  ·  " + self.t("paper_used") % int(round(f["used_pct"]))) if f.get("used_pct") is not None else u""
        if m is None:
            return self.t("fit_off") + used, GREY
        if f.get("fits") is False:
            return self.t("fit_short") % (int(round(f.get("short_mm") or 0)), m) + used, RED
        return self.t("fit_ok") % m + used, GREEN

    def _paper(self):
        """2026-11-17 (user, G19 ACD.04 'a lot of empty spaces'): the paper-fit suggestion for the whole run, or
        None. Multi: every group must allow it, and the scale suits them all (the largest suggested number)."""
        jr = self.jobs_res or {}
        if "papers" in jr:
            ps = jr["papers"]
            if not ps or None in ps:
                return None
            p = dict(ps[0])
            p["suggest_scale"] = max([x["suggest_scale"] for x in ps])
            p["used_pct"] = max([x["used_pct"] for x in ps])
            p["used_after"] = None              # per group; not added up
            p["needs_tpl_copy"] = any([x.get("needs_tpl_copy") for x in ps])
            return p
        return jr.get("paper")

    def _paper_box(self, b):
        """Preview: one line + a 'Use 1:xx' button (sets the sheet scale, and Copy templates when a template locks
        its own scale, then the sheets are worked out again). Nothing is made until Create."""
        p = self._paper()
        if not p or self.kind == "room":
            return
        txt = self.t("paper_low") % (int(round(p["used_pct"])), p["scale"], p["suggest_scale"])
        if p.get("used_after") is not None:
            txt += u" " + self.t("paper_after") % int(round(p["used_after"]))
        txt += u"."
        if p.get("needs_tpl_copy") and not self._tpl_copy():
            txt += u" " + self.t("paper_tpl")
        b.Children.Add(self._text(txt, ORANGE, bold=True, margin=Thickness(0, 8, 0, 2)))
        self._paper_new = (int(p["suggest_scale"]), bool(p.get("needs_tpl_copy")))
        row = WrapPanel()
        row.Children.Add(self._button(self.t("paper_use") % self._paper_new[0], self.on_paper_use, main=True))
        b.Children.Add(row)
        b.Children.Add(self._text(self.t("paper_tip"), GREY, size=10))

    @safe
    def on_paper_use(self, s, e):
        sc, tpl = getattr(self, "_paper_new", (None, False))
        if not sc:
            return
        self.edit["scale"] = sc
        if tpl:
            self.edit["tpl_copy"] = True        # else the locking template keeps its own scale
        self.jobs_res = None
        self._refresh()

    def _parent_name(self):
        v = self.doc.GetElement(DT.eid(self.parent_id)) if self.parent_id else None
        return v.Name if v is not None else u"-"

    # ------------------------------------------------------------------ live panel
    def _live(self):
        lv = self.live
        lv.Children.Clear()
        c = self._callout()
        if self._multi():
            head = self.t("sum_groups") % len(self._on_groups())
        else:
            head = self.items[self.item_idx].get("name") if (self.new_mode and 0 <= self.item_idx < len(self.items)) \
                else (c["name"] if c else u"-")
        lv.Children.Add(self._text(head or u"-", bold=True))
        lv.Children.Add(self._text(u"%s → %s  ·  %s" % (self.lv_from or u"-", self.lv_to or u"-",
                                                        u" + ".join(self._views()) or u"-"), GREY))
        jr = self._jobs() if self.step >= 3 else self.jobs_res     # building jobs costs a few s: Preview only
        if self._multi():
            for g in self._on_groups():
                if not g.get("reuse_id"):
                    lv.Children.Add(self._text(u"▭ " + self.t("later_jobs") % g.get("name"), GREY, size=10))
        if jr is not None:
            nv = 0
            for s in jr.get("sheets") or []:
                nv += s.get("views", 0)
                row = StackPanel()
                row.Orientation = Orientation.Horizontal
                row.Margin = Thickness(0, 2, 0, 2)
                box = Rectangle()
                box.Width = 34
                box.Height = 24
                box.Stroke = BLUE
                box.StrokeThickness = 1.5
                box.Fill = Brushes.White
                box.Margin = Thickness(0, 0, 8, 0)
                row.Children.Add(box)
                row.Children.Add(self._text(u"%s\n%s" % (s["number"], s["name"]), size=11,
                                            margin=Thickness(0, 0, 0, 0)))
                lv.Children.Add(row)
                ft, fc = self._fit_text(s)          # 2026-11-11: fit with the annotation margin
                lv.Children.Add(self._text(ft, fc, size=10, margin=Thickness(42, 0, 0, 2)))
            lv.Children.Add(self._text(self.t("jobs_n") % (len(jr.get("sheets") or []), nv), bold=True))
            for a in jr.get("ask") or []:
                lv.Children.Add(self._text(u"✕ " + a, RED))
        if hasattr(self, "_check_rows"):
            bars = WrapPanel()
            for st, what, detail in self._check_rows:
                bar = Rectangle()
                bar.Width = 22
                bar.Height = 6
                bar.Margin = Thickness(0, 4, 3, 0)
                bar.Fill = STATUS_BRUSH[st]
                bar.ToolTip = u"%s: %s" % (CHECK_WORDS.get(what, what), detail)
                bars.Children.Add(bar)
            lv.Children.Add(bars)
        if self.step == 3 and self.rf_open:
            self._map(lv)
        if self.step == 3 or jr is not None:
            s, nv = DT.estimate_s(self._make_plan(light=True))
            lv.Children.Add(self._text(u"≈ %d min" % max(1, int(round(s / 60.0))), BLUE, bold=True,
                                       margin=Thickness(0, 8, 0, 0)))

    def _map(self, panel):
        """Numbered map of the spaces of one scanned level (red = no finish yet, blue = ticked)."""
        sc = self.scans.get(self.map_level)
        if not sc or sc.get("error") or not sc.get("rows"):
            return
        rows = sc["rows"]
        xs, ys = [], []
        for r in rows:
            for pt in r.get("outline") or []:
                xs.append(pt[0])
                ys.append(pt[1])
        if not xs:
            return
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        k = min(MAP_W / max(x1 - x0, 1e-6), MAP_H / max(y1 - y0, 1e-6)) * 0.95
        cv = Canvas()
        cv.Width = MAP_W
        cv.Height = MAP_H
        cv.Background = Brushes.White
        cv.Margin = Thickness(0, 8, 0, 0)
        for i in range(len(rows)):
            r = rows[i]
            pts = PointCollection()
            for pt in r.get("outline") or []:
                pts.Add(Point((pt[0] - x0) * k + 4, MAP_H - ((pt[1] - y0) * k + 4)))
            poly = Polygon()
            poly.Points = pts
            pk = self.picks.get((self.rf_mode, self.map_level, r["key"]))
            poly.Stroke = BLUE if (pk and pk["on"]) else (RED if r.get("status") == "none" else GREY)
            poly.StrokeThickness = 1.2
            poly.ToolTip = u"%d  %s %s" % (i + 1, r.get("number") or u"", r.get("name") or u"")
            cv.Children.Add(poly)
            num = TextBlock()
            num.Text = u"%d" % (i + 1)
            num.FontSize = 10
            Canvas.SetLeft(num, (r["x"] - x0) * k + 1)
            Canvas.SetTop(num, MAP_H - ((r["y"] - y0) * k + 10))
            cv.Children.Add(num)
        panel.Children.Add(cv)

    # ------------------------------------------------------------------ plan
    def _make_plan(self, light=False):
        jr = self.jobs_res or {}
        plan = {"lang": self.lang, "kind": self.kind, "preset": self.preset, "no_preset": self.mode == "custom",
                "levels": [self.lv_from, self.lv_to],
                "views": self._views(), "per_sheet": "auto", "overrides": self._overrides(),
                "jobs": jr.get("jobs") or [], "annot_on": self.annot_on, "tidy_on": self.tidy_on,
                "tidy_ask": self.tidy_on and self.tidy_ask,
                "rf_on": self.rf_on and bool(self._rf_modes()),
                # v3: material legend on / off, Auto annotate items per plan kind, view-name pattern
                "legend_on": bool(self.legend_on), "annot_items": dict(self.edit.get("ann") or {}),
                "name_pattern": self.edit.get("name_pattern") or u""}
        jc = self._job_cfg()
        for k in ("iso", "first_number", "code", "sheet_params", "per_sheet"):
            if k in jc:
                plan[k] = jc[k]
        if self._multi() and self.kind == "room":
            # Phòng kỹ thuật: one group per level holding its rooms (existing callout or one to make)
            groups = []
            for lv, gs in self._room_levels():
                rooms = []
                for g in gs:
                    if g.get("reuse_id"):
                        rooms.append({"callout_id": g["reuse_id"], "name": g.get("name")})
                    else:
                        rooms.append({"new_callout": {"parent_id": g.get("parent_id"), "item": g},
                                      "name": g.get("name")})
                groups.append({"levels": [lv, lv], "name": lv, "rooms": rooms})
            plan["groups"] = groups
            plan["n_sheets_guess"] = len(groups)
            plan["rf_auto"] = True
            plan["rf_auto_h"] = self._room_auto_h()
            plan["room_name"] = self.edit.get("sheet_name") or DT.room_name_base(self._p())
            plan.pop("code", None)
        elif self._multi():
            groups = []
            for g in self._on_groups():
                lv = g.get("levels") or []
                e = {"levels": [lv[0], lv[-1]] if lv else [self.lv_from, self.lv_to], "name": g.get("name")}
                if g.get("reuse_id"):
                    e["callout_id"] = g["reuse_id"]
                else:
                    e["new_callout"] = {"parent_id": g.get("parent_id"), "item": g}
                groups.append(e)
            plan["groups"] = groups
            plan["n_sheets_guess"] = len(groups)
            plan.pop("code", None)
        elif self.new_mode:
            plan["n_sheets_guess"] = 1
            if 0 <= self.item_idx < len(self.items):
                plan["new_callout"] = {"parent_id": self.parent_id, "item": self.items[self.item_idx]}
        else:
            plan["callout_id"] = self.callout_id
        if self.kp_mode == "new" and self.kp_name:
            plan["keyplan_new"] = {"name": self.kp_name, "link": self.kp_link, "level": self.lv_from}
        if light:
            return plan
        plan["tb_yes"] = list(getattr(self, "_tb_yes", []) or [])
        plan["tb_ticks"] = sorted(self.tb_ticks)
        plan["tb_texts"] = {self.author_param: self.author_value} if self.author_param and self.author_value else {}
        if self.rf_on and self._rf_modes():
            self._scan_all()
            self._default_picks()
        picks = {}
        later = False
        for lid, lname, cid in self._job_levels():
            if not cid:
                later = True
        for (mode, lid, key), pk in self.picks.items():
            # 2026-11-17: ticked-off rooms are sent too ("on": False): step 4 now builds every unfinished room by
            # itself and leaves these out; a ticked room without a type is left to the automatic choice
            if pk["on"] and not pk["type"]:
                continue
            sc = self.scans.get(lid) or {}
            for r in sc.get("rows") or []:
                if r["key"] == key:
                    h = None
                    try:
                        h = float((pk["height"] or u"").replace(u",", u".")) if pk["height"] else None
                    except ValueError:
                        h = None
                    picks.setdefault(mode, []).append({"on": bool(pk["on"]),
                                                       "x": r["x"], "y": r["y"], "type": pk["type"], "height": h,
                                                       "area_m2": r.get("area_m2") or 0,
                                                       "level_id": lid, "any_level": later})
        plan["rf_picks"] = picks
        return plan

    # ------------------------------------------------------------------ checks per step
    def _check_step(self, no):
        """v3 steps: 1 start, 2 settings (where + plans + sheet + steps), 3 preview (room finish heights)."""
        if no == 1:
            return None
        if no == 2:
            if self._multi():
                if not self.lv_from or not self.lv_to:
                    return self.t("e_levels")
                if not self._on_groups():
                    return self.t("e_groups")
            else:
                if self._active_plan()[0] is None:
                    return self.t("no_plan")
                msg = self._check_step_old(1)
                if msg:
                    return msg
            if not self._views():
                return self.t("e_views")
            if self._missing_tpl():
                return self.t("e_tpl") % u", ".join(self._missing_tpl())
            if self.edit.get("margin_bad"):
                return self.t("e_h")
            return self._check_step_old(2)
        return self._check_step_old(3)

    def _check_step_old(self, no):
        if no == 1:
            if self.new_mode:
                if not (0 <= self.item_idx < len(self.items)):
                    return self.t("e_pick")
            elif not self.callout_id:
                return self.t("e_callout")
            if not self.lv_from or not self.lv_to:
                return self.t("e_levels")
            if not self._views():
                return self.t("e_views")
        if no == 2:
            for st, what, detail in self._check():
                if st == "bad":
                    return self.t("e_bad")
            if self.kp_mode == "new" and not self.kp_name.strip():
                return self.t("e_kpname")
            if self.kp_mode == "new":
                import av_dan_trang as core
                if not core.list_legends(self.doc):     # the Keyplan tool would stop the whole run
                    return self.t("no_legend")
            jr = self._jobs()
            if jr is not None and jr.get("ask"):
                for a in jr["ask"]:
                    if u"first_number" in a and not self.first_number:
                        return self.t("e_num")
                return self.t("e_jobs") % u"; ".join(jr["ask"])
        if no == 3:
            for (mode, lid, key), pk in self.picks.items():
                if pk["on"] and pk["height"]:
                    try:
                        float(pk["height"].replace(u",", u"."))
                    except ValueError:
                        return self.t("e_h")
        return None

    # ------------------------------------------------------------------ handlers
    def _lang_handler(self, code):
        @safe
        def h(s, e):
            self.lang = code
            self._refresh()
        return h

    def _goto_handler(self, no):
        @safe
        def h(s, e):
            self.goto(no)
        return h

    def goto(self, no):
        no = max(1, min(3, int(no)))
        self.confirm = None
        self.naming = None
        if no > self.step:
            for k in range(self.step, no):
                msg = self._check_step(k)
                if msg:
                    self.step = k
                    self._refresh()
                    self._status(msg, RED)
                    return
                self.done.add(k)
        self.step = no
        self._refresh()
        self._status(u"")

    @safe
    def on_next(self, s, e):
        self.goto(self.step + 1)

    @safe
    def on_back(self, s, e):
        if self.step > 1:
            self.goto(self.step - 1)

    @safe
    def on_cancel(self, s, e):
        self.choice = None
        self.Close()

    @safe
    def on_create(self, s, e):
        for k in (1, 2, 3):                 # Create re-checks every step
            msg = self._check_step(k)
            if msg:
                self.step = k
                self._refresh()
                self._status(msg, RED)
                return
        self.plan = self._make_plan()
        self.choice = "create"
        self.remember = {"lang": self.lang, "kind": self.kind, "preset": self.preset, "mode": self.mode,
                         "author_param": self.author_param, "author_value": self.author_value,
                         "c_tb": self.c_tb,
                         # ensure_ascii=False: IronPython's ascii encoder .decode()s non-ascii text and fails
                         # ("can't decode byte 0xc1": the Á of LÁT SÀN, user screenshot 2026-11-11; as av_keyplan)
                         "c_rows": __import__("json").dumps(self.c_rows, ensure_ascii=False)}
        if self.mode == "custom":               # v3: Custom keeps its own step-2 settings for next time
            self.remember["c_edit"] = __import__("json").dumps(
                dict((k, v) for k, v in self.edit.items() if k != "margin_bad"), ensure_ascii=False)
        self.Close()

    # ------------------------------------------------------------------ v3 handlers
    def _tab_handler(self, tab):
        @safe
        def h(s, e):
            self.tab = tab
            self._refresh()
        return h

    def _co_mode_handler(self, md):
        @safe
        def h(s, e):
            self.co_mode = md
            self._refresh()
        return h

    @safe
    def on_pick(self, s, e):
        """Close; script.py lets the user click a callout in the open plan, then opens the window again."""
        self.choice = "pick"
        self.Close()

    def _plan_on_handler(self, suf):
        @safe
        def h(s, e):
            self.view_on[suf] = bool(s.IsChecked)
            if self.mode == "custom":
                self.c_rows.setdefault(suf, {})["on"] = bool(s.IsChecked)
            self.jobs_res = None
            self._refresh()
        return h

    def _plan_tpl_handler(self, suf, choices):
        @safe
        def h(s, e):
            if self._building:
                return
            i = s.SelectedIndex
            val = choices[i] if 0 < i < len(choices) else u""
            if self.mode == "custom":
                self.c_rows.setdefault(suf, {})["tpl"] = val
                self.c_rows[suf]["on"] = bool(self.view_on.get(suf))
            elif val:
                self._fixes()[u"tpl|" + suf] = val
            else:
                self._fixes().pop(u"tpl|" + suf, None)
            self.jobs_res = None
            self._refresh()
        return h

    @safe
    def on_tpl_copy(self, s, e):
        self.edit["tpl_copy"] = bool(s.IsChecked)
        self.jobs_res = None
        self._refresh()

    def _flag(self, key, default):
        """2026-11-17: a preset on/off setting of Dàn trang hoàn thiện (trim_grids, kp_by_level): this run's tick,
        else the preset's value, else `default` (Custom: the default)."""
        if key in self.edit:
            return bool(self.edit[key])
        if self.mode == "custom":
            return default
        return bool(self._p().get(key, default))

    def _flag_handler(self, key):
        @safe
        def h(s, e):
            self.edit[key] = bool(s.IsChecked)
            self.jobs_res = None
            self._refresh()
        return h

    @safe
    def on_tb3(self, s, e):
        if self._building:
            return
        tbs = self._titleblocks()
        i = self.cb_tb3.SelectedIndex
        if 0 <= i < len(tbs):
            if self.mode == "custom":
                self.c_tb = tbs[i]
            else:
                self._fixes()[u"tb"] = tbs[i]
            self.jobs_res = None
        self._refresh()

    @safe
    def on_scale(self, s, e):
        if self._building:
            return
        i = self.cb_sc.SelectedIndex
        if 0 <= i < len(SCALES):
            self.edit["scale"] = SCALES[i]
            self.jobs_res = None
        self._refresh()

    @safe
    def on_sname(self, s, e):
        self.edit["sheet_name"] = (self.tx_sname.Text or u"").strip()
        self.jobs_res = None

    @safe
    def on_margin(self, s, e):
        txt = (self.tx_margin.Text or u"").strip().replace(u",", u".")
        self.edit.pop("margin_bad", None)
        if not txt:
            self.edit["margin"] = None
        else:
            try:
                self.edit["margin"] = float(txt)
            except ValueError:
                self.edit["margin_bad"] = True
        self.jobs_res = None

    @safe
    def on_lg_open(self, s, e):
        self.lg_open = not getattr(self, "lg_open", False)
        self._refresh()

    def _lg_handler(self, name):
        @safe
        def h(s, e):
            cur = self._legends_now()
            if s.IsChecked and name not in cur:
                cur.append(name)
            elif not s.IsChecked and name in cur:
                cur.remove(name)
            self.edit["legends"] = cur
            self.jobs_res = None
            self._refresh()
        return h

    @safe
    def on_legend_on(self, s, e):
        self.legend_on = not self.legend_on
        self._refresh()

    def _adv_handler(self, n):
        @safe
        def h(s, e):
            self.adv_sel = n
            self._refresh()
        return h

    def _vt_handler(self, suf, vts):
        @safe
        def h(s, e):
            if self._building:
                return
            i = s.SelectedIndex - 1
            if self.mode == "custom":
                self.c_rows.setdefault(suf, {})["vt"] = vts[i] if 0 <= i < len(vts) else u""
            elif 0 <= i < len(vts):
                self._fixes()[u"vt|" + suf] = vts[i]
            else:
                self._fixes().pop(u"vt|" + suf, None)
            self.jobs_res = None
            self._refresh()
        return h

    def _ann_handler(self, kind, key):
        @safe
        def h(s, e):
            items = self._ann_items(kind) or []
            if key in items:
                items.remove(key)
            else:
                items.append(key)
            ann = dict(self.edit.get("ann") or {})
            ann[kind] = items
            self.edit["ann"] = ann
            self._refresh()
        return h

    @safe
    def on_pattern(self, s, e):
        self.edit["name_pattern"] = self.tx_pat.Text or u""
        if not self.edit["name_pattern"].strip():
            self.edit.pop("name_pattern", None)

    @safe
    def on_rf_open(self, s, e):
        self.rf_open = not self.rf_open
        self._refresh()

    # ---- presets (sketch: Rename / Delete on step 1, Update preset / Save as new on step 2)
    @safe
    def on_rename(self, s, e):
        self.naming = "rename"
        self.confirm = None
        self._refresh()

    @safe
    def on_delete(self, s, e):
        if self.confirm != ("del", self.preset):
            self.confirm = ("del", self.preset)     # first click: ask
            self._refresh()
            return
        name = self.preset
        DT.delete_preset(name)
        self.presets, cur = DT.presets()
        self.preset_names = sorted(self.presets.keys())
        self.preset = self.preset_names[0] if self.preset_names else u""
        self.confirm = None
        self._apply_preset()
        self._refresh()
        self._status(self.t("deleted") % name, GREEN)

    @safe
    def on_update(self, s, e):
        if self.confirm != ("upd", self.preset):
            self.confirm = ("upd", self.preset)
            self._refresh()
            return
        DT.save_preset(self.preset, self._preset_data(self._p()))
        self._after_save(self.preset)

    @safe
    def on_save_new(self, s, e):
        self.naming = "new"
        self.confirm = None
        self._refresh()

    @safe
    def on_name_ok(self, s, e):
        name = (self.tx_pname.Text or u"").strip()
        if self.naming == "rename":
            if not name or (name in self.presets and name != self.preset):
                self._status(self.t("e_name"), RED)
                return
            old = self.preset
            DT.rename_preset(old, name)
            self.naming = None
            self.presets, cur = DT.presets()
            self.preset_names = sorted(self.presets.keys())
            self.preset = name
            self._refresh()
            self._status(self.t("renamed") % name, GREEN)
            return
        if not name or name in self.presets:
            self._status(self.t("e_name"), RED)
            return
        base = self._p() if self.mode != "custom" else {}
        DT.save_preset(name, self._preset_data(base))
        self._after_save(name)

    def _after_save(self, name):
        self.naming = None
        self.confirm = None
        self.presets, cur = DT.presets()
        self.preset_names = sorted(self.presets.keys())
        if self.mode != "custom":
            self.preset = name
            self.fix = {}
            self._apply_preset()
        self._refresh()
        self._status(self.t("saved") % name, GREEN)

    def _preset_data(self, base):
        """This window's settings as a Dàn trang preset (keys of av_dan_trang.PRESET_KEYS), over `base`."""
        import copy
        d = copy.deepcopy(dict(base or {}))
        rows = self._recipe()
        d["view_rows"] = [list(r) for r in rows]
        d["wz_ticks"] = [bool(self.view_on.get(r[0])) for r in rows]
        d["count"] = len([r for r in rows if self.view_on.get(r[0])])
        d["titleblock"] = self._tb_label()
        d["scale"] = self._sheet_scale()
        d["annot_margin_mm"] = self._margin()
        d["tpl_scale_copy"] = self._tpl_copy()
        d["trim_grids"] = self._flag("trim_grids", False)       # 2026-11-17
        d["kp_by_level"] = self._flag("kp_by_level", True)
        d["legends"] = self._legends_now()
        d["legend"] = u""
        kp = self.kp_name if self.kp_mode == "new" else (self.kp_mode if self.kp_mode not in ("keep", "none", "new")
                                                          else u"")
        if self.kp_mode == "none":
            d["loc_on"] = False
        elif kp:
            d.update({"loc_on": True, "wz_loc_kind": "keyplan", "wz_keyplan": kp})
        d["wz_iso"] = bool(self.iso)
        if not self.iso:
            d["val_gd"], d["val_tm"] = self.gd, self.tm
        return d

    def _kind_handler(self, k):
        @safe
        def h(s, e):
            changed = k != self.kind
            self.kind = k
            self.offer = None
            self.offer_used = False
            self.items = []
            self.item_idx = -1
            if self.mode == "preset" and changed:
                # Phòng kỹ thuật takes its own preset (made from A.CD.29.01, 2026-11-13); lift / stair leave it
                if k == "room" and ROOM_PRESET in self.presets:
                    self.preset = ROOM_PRESET
                    self._apply_preset()
                elif k != "room" and self.preset == ROOM_PRESET:
                    want = self.rem("preset", u"")
                    others = [n for n in self.preset_names if n != ROOM_PRESET]
                    self.preset = want if (want in self.presets and want != ROOM_PRESET) else \
                        (others[0] if others else u"")
                    self._apply_preset()
                self.fix = {}
                self.groups = []                    # found for the other kind
                self.group_on = {}
                self.jobs_res = None
            self._pick_default_callout()
            self._refresh()
        return h

    @safe
    def on_callout(self, s, e):
        if self._building:
            return
        cs = self._callouts()
        i = self.cb_callout.SelectedIndex
        if 0 <= i < len(cs):
            self.callout_id = cs[i]["id"]
            self.new_mode = False
        elif i == len(cs) and self.kind != "apt":
            self.new_mode = True
            self.callout_id = 0
        self._levels_for_callout()
        self._refresh()

    @safe
    def on_parent(self, s, e):
        if self._building:
            return
        plans = self._floor_plans()
        i = self.cb_parent.SelectedIndex
        if 0 <= i < len(plans):
            self.parent_id = plans[i][0]
            self.items = []
            self.item_idx = -1
            self._levels_for_callout()
        self._refresh()

    @safe
    def on_find(self, s, e):
        if not self.parent_id:
            self._status(self.t("e_pick"), RED)
            return
        import av_callout_core as CC
        parent = self.doc.GetElement(DT.eid(self.parent_id))
        d = CC.DEFAULTS
        items, notes = CC.find_items(self.doc, parent, float(d.get("margin_mm") or 0), self.lang,
                                     {"pattern_core": d["pattern_core"], "pattern_stair": d["pattern_stair"]})
        want = "stair" if self.kind == "stair" else "core"
        self.items = [it for it in items if it.get("kind") == want]
        self.item_idx = 0 if self.items else -1
        self._refresh()
        self._status(u"; ".join(notes) if notes else u"%d" % len(self.items))

    @safe
    def on_item(self, s, e):
        if self._building:
            return
        self.item_idx = self.cb_item.SelectedIndex
        self._refresh()

    @safe
    def on_from(self, s, e):
        if self._building:
            return
        i = self.cb_from.SelectedIndex
        if 0 <= i < len(self.levels):
            self.lv_from = self.levels[i]["name"]
            self.jobs_res = None
        self._refresh()

    @safe
    def on_to(self, s, e):
        if self._building:
            return
        i = self.cb_to.SelectedIndex
        if 0 <= i < len(self.levels):
            self.lv_to = self.levels[i]["name"]
            self.jobs_res = None
        self._refresh()

    def _view_handler(self, name):
        @safe
        def h(s, e):
            self.view_on[name] = not self.view_on.get(name)
            self.jobs_res = None
            self._refresh()
        return h

    @safe
    def on_preset(self, s, e):
        if self._building:
            return
        i = self.cb_preset.SelectedIndex
        if self.mode == "custom":               # v2: first row = tool defaults
            if i == 0:
                self.preset = u""
                self._apply_preset()
            i -= 1
        if 0 <= i < len(self.preset_names):
            if self.preset_names[i] != self.preset:
                self.fix = {}                   # picks belong to the preset they were made for
            self.preset = self.preset_names[i]
            self._apply_preset()
        self._refresh()

    @safe
    def on_offer(self, s, e):
        self.offer_used = not self.offer_used
        self.jobs_res = None
        self._refresh()

    @safe
    def on_kp(self, s, e):
        if self._building:
            return
        i = self.cb_kp.SelectedIndex
        if 0 <= i < len(self._kp_keys):
            self.kp_mode = self._kp_keys[i]
            self.jobs_res = None
        self._refresh()

    @safe
    def on_kp_name(self, s, e):
        self.kp_name = self.tx_kp.Text or u""

    @safe
    def on_kp_link(self, s, e):
        if self._building:
            return
        i = self.cb_link.SelectedIndex
        if 0 <= i < len(self._link_keys):
            self.kp_link = self._link_keys[i]

    @safe
    def on_num(self, s, e):
        self.first_number = (self.tx_num.Text or u"").strip()
        self.jobs_res = None

    @safe
    def on_iso(self, s, e):
        self.iso = not self.iso
        self.jobs_res = None
        self._refresh()

    @safe
    def on_gd(self, s, e):
        if self._building:
            return
        self.gd = (self.cb_gd.Text or u"").strip()
        self.jobs_res = None

    @safe
    def on_tm(self, s, e):
        if self._building:
            return
        self.tm = (self.cb_tm.Text or u"").strip()
        self.jobs_res = None

    @safe
    def on_code(self, s, e):
        self.code = (self.tx_code.Text or u"").strip()
        self.jobs_res = None

    def _per_handler(self, val):
        @safe
        def h(s, e):
            self.per_sheet = val
            self.jobs_res = None
            self._refresh()
        return h

    def _tb_handler(self, name):
        @safe
        def h(s, e):
            if name in self.tb_ticks:
                self.tb_ticks.discard(name)
            else:
                self.tb_ticks.add(name)
            self._refresh()
        return h

    @safe
    def on_author_param(self, s, e):
        if self._building:
            return
        i = self.cb_author.SelectedIndex
        if 0 <= i < len(self._tb_txt):
            self.author_param = self._tb_txt[i]

    @safe
    def on_author_value(self, s, e):
        self.author_value = self.tx_author.Text or u""

    @safe
    def on_rf_toggle(self, s, e):
        self.rf_on = not self.rf_on
        self._refresh()

    def _mode_handler(self, md):
        @safe
        def h(s, e):
            self.rf_mode = md
            self._refresh()
        return h

    @safe
    def _scan_all(self):
        """Scan every planned level's callout once (cached). 2026-11-11: run on its own when the Room
        finishes step opens and at Create; before, nothing was built unless the user pressed Scan."""
        n = 0
        for lid, lname, cid in self._job_levels():
            if not cid or lid in self.scans:
                continue
            view = self.doc.GetElement(DT.eid(cid))
            try:
                self.scans[lid] = self.scanner(view)
            except Exception as err:
                self.scans[lid] = {"error": u"%s" % err, "rows": []}
            if not self.map_level:
                self.map_level = lid
            n += 1
        return n

    def _default_picks(self):
        """Picks for every finish mode (floor AND ceiling), not only the tab the user opened."""
        for md in self._rf_modes():
            for lid, sc in self.scans.items():
                for r in sc.get("rows") or []:
                    self._pick(md, lid, r)

    def on_scan(self, s, e):
        self._status(self.t("busy"))
        n = self._scan_all()
        self._refresh()
        self._status(u"%d" % n)

    def _pick_handler(self, mode, lid, key):
        @safe
        def h(s, e):
            pk = self.picks.get((mode, lid, key))
            if pk is not None:
                pk["on"] = bool(s.IsChecked)
            self.map_level = lid
            self._live()
        return h

    def _type_handler(self, mode, lid, key):
        @safe
        def h(s, e):
            if self._building:
                return
            names = self._choices(mode)[0]
            i = s.SelectedIndex
            pk = self.picks.get((mode, lid, key))
            if pk is not None and 0 <= i < len(names):
                pk["type"] = names[i]
                pk["height"] = self._default_h(mode, lid, names[i])
                self._refresh()
        return h

    def _h_handler(self, mode, lid, key):
        @safe
        def h(s, e):
            pk = self.picks.get((mode, lid, key))
            if pk is not None:
                pk["height"] = s.Text or u""
        return h

    @safe
    def on_annot(self, s, e):
        self.annot_on = not self.annot_on
        self._refresh()

    @safe
    def on_tidy(self, s, e):
        self.tidy_on = not self.tidy_on
        self._refresh()

    @safe
    def on_tidy_ask(self, s, e):
        self.tidy_ask = not self.tidy_ask
        self._refresh()
