"""UI texts (vi / en / ar) for: the day of a movement, slips with several items."""

from personal_warehouse.i18n.core import add as _t


_t("mv_date", "Ngày giao dịch", "Date", "تاريخ الحركة")
_t("mv_date_hint", "Chọn ngày trước nếu hàng đã nhập hoặc xuất từ hôm đó. Tồn của các ngày sau được tính lại.",
   "Choose an earlier day if the goods moved then. Stock of the days after it is recalculated.",
   "اختر يومًا سابقًا إذا تحركت البضاعة فيه. يعاد حساب مخزون الأيام التالية.")
_t("mv_err_date", "Ngày giao dịch không đúng.", "The date is not valid.", "التاريخ غير صحيح.")
_t("mv_err_future", "Ngày giao dịch không được sau hôm nay.", "The date cannot be after today.", "لا يمكن أن يكون التاريخ بعد اليوم.")
_t("mv_err_adj_day", "Điều chỉnh là số đếm được lúc này, nên chỉ ghi cho hôm nay.",
   "An adjustment is what you counted just now, so it is always written for today.", "التسوية هي ما تم عده الآن، لذلك تسجل لليوم فقط.")
_t("mv_err_counted", "{0}: tồn đã được đếm hoặc ghi tồn đầu ngày {1}, nên không ghi được cho ngày {2}. Hãy chọn từ ngày {1}.",
   "{0}: the stock was counted or opened on {1}, so nothing can be written for {2}. Choose {1} or later.",
   "{0}: تم عد المخزون أو فتحه يوم {1}، لذلك لا يمكن التسجيل ليوم {2}. اختر {1} أو بعده.")
_t("mv_err_short_then", "{0}: ngày {1} trong kho chỉ có {2} {3}.", "{0}: on {1} there were only {2} {3} in stock.",
   "{0}: في {1} كان المتوفر {2} {3} فقط.")
_t("mv_err_short_later", "{0}: ghi như vậy thì tồn ngày {1} sẽ dưới 0.", "{0}: this would leave the stock of {1} below zero.",
   "{0}: هذا يجعل مخزون يوم {1} أقل من صفر.")

_t("sl_one", "Một món", "One item", "صنف واحد")
_t("sl_many", "Phiếu nhiều món", "Several items", "عدة أصناف")
_t("sl_sub", "Thêm từng món vào phiếu rồi lưu một lần. Lưu hết hoặc không lưu dòng nào.",
   "Add the items to the slip, then save once. Either every line is saved or none.",
   "أضف الأصناف إلى السند ثم احفظ مرة واحدة. تُحفظ كل الأسطر أو لا شيء.")
_t("sl_partner", "Nhà cung cấp / người nhận", "Supplier / receiver", "المورد / المستلم")
_t("sl_note", "Ghi chú", "Note", "ملاحظات")
_t("sl_add", "Thêm vào phiếu", "Add to slip", "إضافة إلى السند")
_t("sl_save", "Lưu phiếu ({0} dòng)", "Save slip ({0} lines)", "حفظ السند ({0} سطر)")
_t("sl_clear", "Xóa hết dòng", "Clear the lines", "مسح الأسطر")
_t("sl_clear_ask", "Bỏ {0} dòng chưa lưu trong phiếu này?", "Drop the {0} unsaved lines of this slip?", "حذف {0} سطر غير محفوظ من هذا السند؟")
_t("sl_none", "Phiếu chưa có dòng nào.", "The slip has no lines yet.", "لا توجد أسطر في السند بعد.")
_t("sl_total", "Tổng tiền", "Total", "الإجمالي")
_t("sl_sum", "Thành tiền", "Amount", "المبلغ")
_t("sl_edit", "Sửa dòng", "Edit line", "تعديل السطر")
_t("sl_remove", "Bỏ dòng", "Remove line", "حذف السطر")
_t("sl_short", "Trong kho còn {0}", "{0} in stock", "المتوفر {0}")
_t("sl_type_locked", "Bỏ hết dòng nếu muốn đổi loại phiếu.", "Clear the lines to change the type.", "امسح الأسطر لتغيير النوع.")
_t("sl_n", "Phiếu #{0}", "Slip #{0}", "سند #{0}")
_t("sl_title_n", "{0}: phiếu #{1}", "{0}: slip #{1}", "{0}: سند #{1}")
_t("sl_done", "{0}: đã lưu phiếu #{1}, {2} dòng.", "{0}: slip #{1} saved, {2} lines.", "{0}: تم حفظ السند #{1}، {2} سطر.")
_t("sl_low", "Sắp hết hoặc đã hết: {0}", "Low or out of stock: {0}", "منخفض أو نفد: {0}")
_t("sl_undone", "Phiếu này đã được hoàn tác.", "This slip was undone.", "تم التراجع عن هذا السند.")
_t("sl_err_empty", "Phiếu chưa có dòng nào.", "The slip has no lines yet.", "لا توجد أسطر في السند بعد.")
_t("sl_err_many", "Một phiếu có tối đa {0} dòng.", "A slip can hold up to {0} lines.", "الحد الأقصى {0} سطر في السند.")
_t("sl_err_line", "Dòng {0}: {1}", "Line {0}: {1}", "السطر {0}: {1}")
_t("sl_err_gone", "Không tìm thấy phiếu này.", "That slip was not found.", "لم يتم العثور على هذا السند.")
_t("sl_tk", "Chọn ngày và lập phiếu nhiều món có trong cửa sổ chính của app.",
   "Choosing the day and slips with several items are in the main window of the app.", "اختيار اليوم وسندات عدة أصناف متاحة في النافذة الرئيسية للتطبيق.")
_t("hx_act_slip", "Phiếu nhiều món", "Slip", "سند متعدد الأصناف")
_t("hx_slip_detail", "{0}, {1} dòng", "{0}, {1} lines", "{0}، {1} سطر")
_t("hx_err_slip", "Có món trong phiếu không còn trong kho hàng, nên không hoàn tác cả phiếu được.",
   "An item of this slip no longer exists, so the slip cannot be undone.", "أحد أصناف السند لم يعد موجودًا، لذلك لا يمكن التراجع عن السند.")
