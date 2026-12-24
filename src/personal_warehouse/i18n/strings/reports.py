"""UI texts (vi / en / ar) for: the report between two days."""

from personal_warehouse.i18n.core import add as _t


_t("nav_report", "Báo cáo", "Report", "التقرير")
_t("rep_title", "Báo cáo", "Report", "التقرير")
_t("rep_sub", "Nhập, xuất, tồn và lãi gộp trong khoảng ngày bạn chọn.", "Stock in, stock out, stock and gross profit between two days.",
   "الإدخال والإخراج والمخزون والربح الإجمالي بين يومين.")
_t("rep_range", "Khoảng ngày", "Range", "الفترة")
_t("rep_from", "Từ ngày", "From", "من")
_t("rep_to", "Đến ngày", "To", "إلى")
_t("rep_today", "Hôm nay", "Today", "اليوم")
_t("rep_week", "7 ngày qua", "Last 7 days", "آخر 7 أيام")
_t("rep_month", "Tháng này", "This month", "هذا الشهر")
_t("rep_last_month", "Tháng trước", "Last month", "الشهر الماضي")
_t("rep_year", "Năm nay", "This year", "هذا العام")
_t("rep_open", "Tồn đầu kỳ", "Opening", "رصيد البداية")
_t("rep_in", "Nhập", "In", "إدخال")
_t("rep_out", "Xuất", "Out", "إخراج")
_t("rep_other", "Điều chỉnh", "Adjusted", "تسويات")
_t("rep_close", "Tồn cuối kỳ", "Closing", "رصيد النهاية")
_t("rep_in_value", "Tiền nhập", "Purchases", "قيمة الإدخال")
_t("rep_revenue", "Tiền bán", "Sales", "المبيعات")
_t("rep_cost", "Giá vốn", "Cost", "التكلفة")
_t("rep_profit", "Lãi gộp", "Gross profit", "الربح الإجمالي")
_t("rep_close_value", "Giá trị tồn", "Stock value", "قيمة المخزون")
_t("rep_total", "Tổng cộng", "Total", "الإجمالي")
_t("rep_margin", "{0}% tiền bán", "{0}% of sales", "{0}% من المبيعات")
_t("rep_n_in", "{0} đơn vị đã nhập", "{0} units in", "{0} وحدة واردة")
_t("rep_n_out", "{0} đơn vị đã xuất", "{0} units out", "{0} وحدة صادرة")
_t("rep_n_stock", "{0} đơn vị, cuối ngày {1}", "{0} units, end of {1}", "{0} وحدة، نهاية {1}")
_t("rep_all", "Hiện cả món không nhập xuất", "Also show items that did not move", "إظهار الأصناف التي لم تتحرك أيضًا")
_t("rep_none", "Không có nhập xuất trong khoảng ngày này.", "Nothing moved between these days.", "لا توجد حركات في هذه الفترة.")
_t("rep_shown", "Đang hiện {0} trong {1} món. File xuất ra có đủ.", "Showing {0} of {1} items. The exported file has them all.",
   "عرض {0} من {1} صنف. الملف المصدر يحتوي على الكل.")
_t("rep_export", "Xuất Excel", "Export to Excel", "تصدير إلى Excel")
_t("rep_notes", "Cách tính", "How it is worked out", "طريقة الحساب")
_t("rep_note_profit", "Lãi gộp = tiền bán trừ giá vốn. Giá vốn là giá nhập ghi ở món hàng lúc lưu phiếu xuất, nên sửa giá nhập về sau không đổi lãi của lần bán cũ.",
   "Gross profit = sales minus cost. The cost is the purchase price of the item when the stock-out was saved, so changing it later does not change past profit.",
   "الربح الإجمالي = المبيعات ناقص التكلفة. التكلفة هي سعر شراء الصنف وقت حفظ الإخراج، لذلك لا يغير تعديل السعر لاحقًا ربح المبيعات السابقة.")
_t("rep_note_old", "{0} lần bán lưu bằng phiên bản cũ chưa ghi giá vốn, nên tính theo giá nhập hiện tại của món.",
   "{0} sales were saved by an older version without a cost, so the present purchase price of the item is used.",
   "{0} عملية بيع حُفظت بإصدار أقدم دون تكلفة، لذلك يُستخدم سعر الشراء الحالي للصنف.")
_t("rep_note_free", "{0} lần xuất không có giá bán (giá vốn {1}) không tính vào tiền bán và lãi gộp.",
   "{0} stock-outs without a price (cost {1}) are left out of sales and gross profit.",
   "{0} عملية إخراج بلا سعر (التكلفة {1}) غير محسوبة في المبيعات والربح.")
_t("rep_note_value", "Giá trị tồn tính theo giá nhập hiện tại. Tồn đầu khi thêm hàng nằm ở cột Điều chỉnh.",
   "Stock value uses the present purchase price. Opening stock of a new item is in the Adjusted column.",
   "قيمة المخزون بسعر الشراء الحالي. الرصيد الافتتاحي للصنف الجديد في عمود التسويات.")
_t("rep_note_deleted", "Hàng đã xóa hẳn không còn trong báo cáo, kể cả các lần nhập xuất cũ. Muốn giữ số liệu thì ngừng dùng món đó thay vì xóa.",
   "Deleted items are not in the report, nor are their old movements. Archive an item instead of deleting it to keep its figures.",
   "الأصناف المحذوفة وحركاتها القديمة غير موجودة في التقرير. أرشف الصنف بدل حذفه للاحتفاظ بأرقامه.")
_t("rep_err_date", "Hãy chọn đủ hai ngày.", "Choose both days.", "اختر اليومين.")
_t("rep_err_order", "Ngày bắt đầu phải trước ngày kết thúc.", "The first day must be before the last day.", "يجب أن يكون اليوم الأول قبل الأخير.")
