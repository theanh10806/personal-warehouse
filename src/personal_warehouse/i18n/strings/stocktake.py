"""UI texts (vi / en / ar) for: the stocktake."""

from personal_warehouse.i18n.core import add as _t


_t("nav_count", "Kiểm kê", "Stocktake", "الجرد")
_t("ct_title", "Kiểm kê", "Stocktake", "الجرد")
_t("ct_sub", "Quét lần lượt từng món, ghi số đếm được rồi sửa tồn kho một lần.", "Scan item after item, enter what is there, then correct the stock in one step.",
   "امسح الأصناف واحدًا تلو الآخر، أدخل العدد الفعلي، ثم صحّح المخزون دفعة واحدة.")
_t("ct_new", "Bắt đầu kiểm kê", "Start a stocktake", "بدء الجرد")
_t("ct_scope", "Kiểm ở đâu", "Area", "المنطقة")
_t("ct_all", "Cả kho", "Whole warehouse", "المستودع كله")
_t("ct_note", "Ghi chú", "Note", "ملاحظة")
_t("ct_start", "Bắt đầu", "Start", "ابدأ")
_t("ct_how", "Tồn kho chưa đổi trong lúc đếm. Số đếm được lưu ngay, nên bạn đóng app rồi làm tiếp sau cũng được.",
   "The stock does not change while you count. Every number is saved at once, so you can close the app and go on later.",
   "لا يتغير المخزون أثناء العد. يُحفظ كل رقم فورًا، لذا يمكنك إغلاق التطبيق والمتابعة لاحقًا.")
_t("ct_past", "Các lần kiểm kê trước", "Earlier stocktakes", "عمليات الجرد السابقة")
_t("ct_past_none", "Chưa có lần kiểm kê nào.", "No stocktake yet.", "لا يوجد جرد بعد.")
_t("ct_n", "Kiểm kê #{0}", "Stocktake #{0}", "الجرد #{0}")
_t("ct_started", "bắt đầu {0}", "started {0}", "بدأ {0}")
_t("ct_progress", "Đã đếm {0} trong {1} món, {2} món lệch", "{0} of {1} items counted, {2} differ", "تم عد {0} من {1} صنف، {2} مختلف")
_t("ct_scan", "Quét mã, hoặc gõ mã rồi nhấn Enter", "Scan a code, or type it and press Enter", "امسح الرمز أو اكتبه ثم اضغط Enter")
_t("ct_mode", "Mỗi lần quét", "Each scan", "كل مسح")
_t("ct_mode_type", "Gõ số lượng", "Enter a quantity", "إدخال كمية")
_t("ct_mode_add", "Cộng 1", "Adds 1", "يضيف 1")
_t("ct_f_todo", "Chưa đếm", "To count", "لم يُعد")
_t("ct_f_done", "Đã đếm", "Counted", "تم عده")
_t("ct_f_diff", "Lệch", "Different", "مختلف")
_t("ct_f_all", "Tất cả", "All", "الكل")
_t("ct_expected", "Trong app", "In the app", "في التطبيق")
_t("ct_counted", "Đếm được", "Counted", "العدد الفعلي")
_t("ct_diff", "Chênh lệch", "Difference", "الفرق")
_t("ct_qty_of", "Số đếm được của {0}", "Counted quantity of {0}", "العدد الفعلي لـ {0}")
_t("ct_list_hint", "Gõ số vào ô rồi nhấn Enter. Xóa trống ô để bỏ số đã đếm.", "Type a number and press Enter. Empty the box to take a number back.",
   "اكتب رقمًا ثم اضغط Enter. أفرغ الخانة لإلغاء الرقم.")
_t("ct_moved", "có nhập xuất sau khi đếm", "moved after it was counted", "تحرك بعد العد")
_t("ct_elsewhere", "món này thuộc {0}, ngoài phần đang kiểm", "this item belongs to {0}, outside the area", "هذا الصنف يتبع {0} خارج المنطقة")
_t("ct_was", "Đã đếm {0}. Số mới sẽ thay số cũ.", "Counted {0} before. The new number replaces it.", "العدد السابق {0}. الرقم الجديد سيحل محله.")
_t("ct_saved", "{0}: đếm được {1} {2}, trong app {3}", "{0}: counted {1} {2}, in the app {3}", "{0}: العدد {1} {2}، في التطبيق {3}")
_t("ct_save", "Lưu số", "Save", "حفظ")
_t("ct_cleared", "Đã bỏ số đếm của {0}", "Number of {0} taken back", "أُلغي عدد {0}")
_t("ct_archived", "Món này đã ngừng dùng nên không kiểm kê.", "This item is archived, so it is not counted.", "هذا الصنف مؤرشف ولا يُجرد.")
_t("ct_none", "Không có món nào ở mục này.", "Nothing here.", "لا يوجد شيء هنا.")
_t("ct_finish", "Hoàn tất", "Finish", "إنهاء")
_t("ct_finish_title", "Hoàn tất kiểm kê?", "Finish the stocktake?", "إنهاء الجرد؟")
_t("ct_finish_body", "Đã đếm {0} món. App sẽ sửa tồn kho của {1} món lệch: thừa {2}, thiếu {3}, giá trị thay đổi {4} theo giá nhập.",
   "{0} items were counted. The stock of {1} items will be corrected: {2} over, {3} short, value change {4} at purchase price.",
   "تم عد {0} صنف. سيُصحح مخزون {1} صنف: زيادة {2}، نقص {3}، تغير القيمة {4} بسعر الشراء.")
_t("ct_finish_missing", "Còn {0} món chưa đếm, tồn kho của chúng giữ nguyên.", "{0} items were not counted. Their stock stays as it is.",
   "لم يُعد {0} صنف وسيبقى مخزونها كما هو.")
_t("ct_zero", "Coi {0} món chưa đếm là đã hết (tồn về 0)", "Treat the {0} items nobody counted as gone (stock 0)", "اعتبر {0} صنف غير معدود نافدًا (المخزون 0)")
_t("ct_undo_hint", "Bạn có thể hoàn tác cả lần kiểm kê trong Lịch sử thay đổi.", "You can undo the whole stocktake in the change history.",
   "يمكنك التراجع عن الجرد كله من سجل التغييرات.")
_t("ct_done", "Kiểm kê #{0} xong: đếm {1} món, sửa tồn kho {2} món", "Stocktake #{0} done: {1} items counted, {2} corrected",
   "اكتمل الجرد #{0}: عُد {1} صنف وصُحح {2}")
_t("ct_cancel", "Bỏ lần kiểm này", "Discard", "إلغاء الجرد")
_t("ct_cancel_ask", "Bỏ {0} số đã đếm? Tồn kho không thay đổi.", "Discard the {0} numbers counted so far? The stock does not change.",
   "إلغاء {0} رقم؟ لن يتغير المخزون.")
_t("ct_st_done", "Đã xong", "Done", "مكتمل")
_t("ct_st_cancelled", "Đã bỏ", "Discarded", "ملغى")
_t("ct_st_undone", "Đã hoàn tác", "Undone", "تم التراجع")
_t("ct_items", "Số món đếm", "Items counted", "الأصناف المعدودة")
_t("ct_diffs", "Số món lệch", "Items different", "الأصناف المختلفة")
_t("ct_same", "Không có món nào lệch.", "Nothing differed.", "لا يوجد اختلاف.")
_t("ct_shown", "Đang hiện {0} trong {1} món. Gõ tên hoặc mã để lọc.", "Showing {0} of {1} items. Type a name or code to filter.", "عرض {0} من {1}. اكتب للتصفية.")
_t("ct_filter", "Lọc theo tên, mã, vị trí", "Filter by name, code, location", "تصفية بالاسم أو الرمز أو الموقع")
_t("ct_reason", "Kiểm kê #{0}", "Stocktake #{0}", "الجرد #{0}")
_t("ct_err_none", "Không có lần kiểm kê nào đang mở.", "No stocktake is open.", "لا يوجد جرد مفتوح.")
_t("ct_err_open", "Đang có một lần kiểm kê chưa xong.", "A stocktake is already open.", "يوجد جرد مفتوح بالفعل.")
_t("ct_err_empty", "Khu này chưa có món nào để kiểm.", "There is nothing to count in this area.", "لا يوجد ما يُجرد في هذه المنطقة.")
_t("ct_err_nothing", "Bạn chưa đếm món nào.", "Nothing has been counted yet.", "لم يُعد أي صنف بعد.")
_t("ct_err_moved", "{0}: hàng đã xuất nhiều hơn số đếm được. Hãy đếm lại món này.", "{0}: more has gone out than was counted. Count it again.",
   "{0}: خرج أكثر مما عُد. أعد عد هذا الصنف.")
_t("ct_tk", "Kiểm kê có trong cửa sổ chính của app.", "The stocktake is in the main window of the app.", "الجرد متاح في النافذة الرئيسية للتطبيق.")
_t("hx_act_count", "Kiểm kê", "Stocktake", "جرد")
_t("hx_count_detail", "sửa tồn kho {0} món", "stock of {0} items corrected", "تصحيح مخزون {0} صنف")
_t("hx_err_count", "Có món trong lần kiểm kê không còn trong kho hàng, nên không hoàn tác được.", "An item of this stocktake is gone, so it cannot be undone.",
   "أحد أصناف هذا الجرد لم يعد موجودًا، لذا لا يمكن التراجع.")
