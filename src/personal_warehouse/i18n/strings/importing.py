"""UI texts (vi / en / ar) for: importing items from Excel / CSV."""

from personal_warehouse.i18n.core import add as _t


_t("im_btn", "Nhập từ Excel / CSV", "Import Excel / CSV", "استيراد Excel / CSV")
_t("im_title", "Nhập hàng từ file", "Import items from a file", "استيراد الأصناف من ملف")
_t("im_sub", "Chọn file, xem trước từng dòng, rồi mới ghi vào kho.", "Choose a file, check every row, then add them.",
   "اختر ملفًا وراجع كل صف ثم أضفها.")
_t("im_intro", "Dòng đầu của file là tên cột. Chỉ cột tên hàng là bắt buộc. App nhận file .xlsx và .csv, tối đa 20.000 dòng.",
   "The first row of the file holds the column titles. Only the item name is required. Accepts .xlsx and .csv, up to 20,000 rows.",
   "يحتوي الصف الأول على عناوين الأعمدة. اسم الصنف فقط إلزامي. يقبل .xlsx و .csv حتى 20000 صف.")
_t("im_choose", "Chọn file…", "Choose a file…", "اختر ملفًا…")
_t("im_sample", "Lưu file mẫu", "Save a sample file", "حفظ ملف نموذجي")
_t("im_sample_file", "Mau_nhap_hang", "Import_sample", "Import_sample")
_t("im_sample_1", "Ví dụ: Bóng đèn pha", "Example: Headlight bulb", "مثال: لمبة أمامية")
_t("im_sample_2", "Ví dụ: Dây đồng", "Example: Copper wire", "مثال: سلك نحاس")
_t("im_files", "Excel hoặc CSV", "Excel or CSV", "Excel أو CSV")
_t("im_reading", "Đang đọc file…", "Reading the file…", "جارٍ قراءة الملف…")
_t("im_file", "{0}: {1} dòng", "{0}: {1} rows", "{0}: {1} صف")
_t("im_columns", "Cột trong file", "Columns in the file", "أعمدة الملف")
_t("im_columns_hint", "App đã ghép theo tên cột. Hãy sửa nếu chưa đúng.", "Matched by column title. Correct them if needed.",
   "تمت المطابقة حسب العنوان. صحّحها عند الحاجة.")
_t("im_none", "(không có)", "(none)", "(لا يوجد)")
_t("im_need_name", "Hãy chọn cột chứa tên hàng để xem trước.", "Choose the column with the item name to see the preview.",
   "اختر عمود اسم الصنف لعرض المعاينة.")
_t("im_new", "Sẽ thêm", "To add", "ستُضاف")
_t("im_duplicate", "Trùng, bỏ qua", "Duplicate, skipped", "مكرر، سيُتجاوز")
_t("im_error", "Có lỗi, bỏ qua", "Error, skipped", "خطأ، سيُتجاوز")
_t("im_notes", "Sẽ thêm, có lưu ý", "To add, with a note", "ستُضاف مع ملاحظة")
_t("im_opt_place", "Vị trí cho dòng không ghi vị trí", "Place for rows without one", "الموقع للصفوف بلا موقع")
_t("im_opt_strange", "Vị trí chưa có trong app: cũng cho vào vị trí này và ghi vị trí gốc vào ghi chú",
   "Unknown places: use this place too and keep the original in the notes",
   "المواقع غير المعروفة: استخدم هذا الموقع أيضًا واحفظ الأصل في الملاحظات")
_t("im_opt_dup", "Vẫn thêm dòng trùng tên và vị trí", "Add rows with the same name and place anyway",
   "أضف الصفوف ذات الاسم والموقع نفسيهما على أي حال")
_t("im_opt_style", "Số lượng như 1.500 trong file này là", "A quantity such as 1.500 in this file means", "كمية مثل 1.500 في هذا الملف تعني")
_t("im_style_ask", "chưa rõ, báo lỗi", "unclear, report it", "غير واضح، أبلغ عنه")
_t("im_style_group", "1500 (dấu ngăn hàng nghìn)", "1500 (thousands mark)", "1500 (فاصل الآلاف)")
_t("im_style_decimal", "1,5 (dấu thập phân)", "1.5 (decimal mark)", "1.5 (فاصلة عشرية)")
_t("im_col_line", "Dòng", "Row", "الصف")
_t("im_col_result", "Kết quả", "Result", "النتيجة")
_t("im_shown", "Đang hiện {0} dòng, dòng lỗi và dòng trùng ở trên cùng.", "Showing {0} rows, errors and duplicates first.",
   "عرض {0} صف، الأخطاء والمكررات أولًا.")
_t("im_apply", "Thêm {0} món vào kho", "Add {0} items", "إضافة {0} صنف")
_t("im_done", "Đã thêm {0} món từ file.", "Added {0} items from the file.", "تمت إضافة {0} صنف من الملف.")
_t("im_undo_hint", "Muốn bỏ cả lần nhập này: mở Lịch sử và bấm Hoàn tác.", "To take the whole import back: open History and press Undo.",
   "للتراجع عن الاستيراد كله: افتح السجل واضغط تراجع.")
_t("im_nothing", "Không có dòng nào để thêm.", "There is no row to add.", "لا يوجد صف لإضافته.")
_t("im_other_file", "Chọn file khác", "Choose another file", "اختر ملفًا آخر")
_t("im_err_read", "Không đọc được file này. File có thể bị hỏng hoặc có mật khẩu.", "This file could not be read. It may be damaged or have a password.",
   "تعذرت قراءة هذا الملف. قد يكون تالفًا أو محميًا بكلمة مرور.")
_t("im_err_xls", "Đây là file Excel đời cũ (.xls). Hãy mở bằng Excel và lưu lại thành .xlsx hoặc .csv.",
   "This is an old Excel file (.xls). Open it in Excel and save it as .xlsx or .csv.",
   "هذا ملف Excel قديم (.xls). افتحه في Excel واحفظه بصيغة .xlsx أو .csv.")
_t("im_err_type", "App chỉ nhận file .xlsx hoặc .csv.", "Only .xlsx and .csv files are accepted.", "تُقبل ملفات .xlsx و .csv فقط.")
_t("im_err_big", "File quá lớn. Mỗi lần nhập tối đa {0} dòng, hãy chia file ra.", "The file is too large. Up to {0} rows at a time; please split it.",
   "الملف كبير جدًا. الحد {0} صف في كل مرة؛ يرجى تقسيمه.")
_t("im_err_empty", "File không có dòng hàng nào.", "The file has no item rows.", "لا يحتوي الملف على أصناف.")
_t("im_err_openpyxl", "Bản cài này không đọc được Excel. Hãy lưu file thành .csv rồi thử lại.",
   "This installation cannot read Excel. Save the file as .csv and try again.", "لا يمكن قراءة Excel هنا. احفظ الملف بصيغة .csv ثم أعد المحاولة.")
_t("im_err_gone", "Hãy chọn lại file.", "Please choose the file again.", "يرجى اختيار الملف مرة أخرى.")
_t("im_row_name", "Thiếu tên hàng", "No item name", "اسم الصنف مفقود")
_t("im_row_place", "Vị trí “{0}” chưa có trong app", "Place “{0}” is not in the app", "الموقع “{0}” غير موجود في التطبيق")
_t("im_row_place_moved", "Vị trí “{0}” chưa có, sẽ để ở {1}", "Place “{0}” is unknown, will go to {1}", "الموقع “{0}” غير معروف، سيوضع في {1}")
_t("im_row_unit", "Đơn vị “{0}” chưa có, sẽ ghi là khác", "Unit “{0}” is unknown, saved as other", "الوحدة “{0}” غير معروفة، ستُحفظ كأخرى")
_t("im_row_condition", "Tình trạng “{0}” chưa rõ, sẽ ghi là Mới", "Condition “{0}” is unknown, saved as New", "الحالة “{0}” غير معروفة، ستُحفظ كجديد")
_t("im_row_dup_code", "Mã này đã dùng cho {0}", "This code is already used by {0}", "هذا الرمز مستخدم للصنف {0}")
_t("im_row_dup_name", "Trùng tên và vị trí với {0}", "Same name and place as {0}", "نفس الاسم والموقع مثل {0}")
_t("im_row_dup_line", "Trùng với dòng {0} trong file", "Same as row {0} of the file", "مطابق للصف {0} في الملف")
_t("im_row_below", "Giá bán thấp hơn giá nhập", "Selling price below cost", "سعر البيع أقل من التكلفة")
_t("im_note_place", "Vị trí gốc: {0}", "Original place: {0}", "الموقع الأصلي: {0}")
_t("im_note_unit", "Đơn vị gốc: {0}", "Original unit: {0}", "الوحدة الأصلية: {0}")
_t("hx_act_import", "Nhập từ file", "File import", "استيراد من ملف")
_t("hx_act_import_undo", "Bỏ lần nhập từ file", "File import removed", "إلغاء الاستيراد")
_t("hx_import_detail", "{0} món", "{0} items", "{0} صنف")
_t("hx_err_import", "Món {0} {1} đã được sửa hoặc nhập xuất sau lần nhập file, nên không bỏ cả lần nhập được nữa. Hãy hoàn tác thay đổi đó trước.",
   "{0} {1} was changed or moved after the import, so the whole import can no longer be taken back. Undo that change first.",
   "تم تغيير {0} {1} بعد الاستيراد، لذلك لا يمكن التراجع عن الاستيراد كله. تراجع عن ذلك التغيير أولًا.")
_t("rp_import", "Trước khi nhập file", "Before import", "قبل الاستيراد")
