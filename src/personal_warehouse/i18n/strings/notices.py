"""Texts of the Windows notifications and their switches in Settings."""
from personal_warehouse.i18n.core import add as _t

_t("nt_title", "{0} món cần nhập thêm", "{0} items need restocking", "{0} أصناف تحتاج إلى إعادة تخزين")
_t("nt_title_one", "1 món cần nhập thêm", "1 item needs restocking", "صنف واحد يحتاج إلى إعادة تخزين")
_t("nt_out", "Đã hết: {0}", "Out of stock: {0}", "نفد: {0}")
_t("nt_low", "Sắp hết: {0}", "Running low: {0}", "على وشك النفاد: {0}")
_t("nt_more", "{0} và {1} món khác", "{0} and {1} more", "{0} و{1} أخرى")
_t("nt_backup_title", "Sao lưu chưa thành công", "The backup did not work", "لم ينجح النسخ الاحتياطي")
_t("nt_backup_local", "App chưa lưu được bản sao lưu trên máy này. Mở app để xem lý do và thử lại.",
   "The app could not save a backup on this computer. Open it to see why and try again.",
   "تعذر حفظ نسخة احتياطية على هذا الجهاز. افتح التطبيق لمعرفة السبب والمحاولة مجددًا.")
_t("nt_backup_cloud", "Bản lưu lên thư mục cloud chưa được cập nhật. Mở app để xem lý do và thử lại.",
   "The copy in the cloud folder was not updated. Open the app to see why and try again.",
   "لم تُحدّث النسخة في المجلد السحابي. افتح التطبيق لمعرفة السبب والمحاولة مجددًا.")
_t("nt_backup_drop", "Kho ít hàng hơn hẳn bản cloud trước, nên app giữ cả hai bản. Mở app để kiểm tra.",
   "The warehouse has far fewer items than the last cloud copy, so both copies were kept. Open the app to check.",
   "المستودع أصغر بكثير من آخر نسخة سحابية، لذا احتُفظ بالنسختين. افتح التطبيق للتحقق.")
_t("nt_backup_both", "Bản sao lưu trên máy và trên thư mục cloud đều chưa ổn. Mở app để xem lý do.",
   "The backup on this computer and the cloud copy both need attention. Open the app to see why.",
   "النسخة على هذا الجهاز والنسخة السحابية تحتاجان إلى الانتباه. افتح التطبيق لمعرفة السبب.")
_t("nt_backup_short", "Sao lưu cũng chưa thành công, mở app để xem.", "The backup did not work either, open the app.",
   "لم ينجح النسخ الاحتياطي أيضًا، افتح التطبيق.")
_t("nt_try_title", "Thông báo thử", "Test notification", "إشعار تجريبي")
_t("nt_try_open", "Thông báo của app hiện được trên máy này. Bấm vào để mở danh sách sắp hết hàng.",
   "Notifications work on this computer. Click to open the low stock list.",
   "تعمل الإشعارات على هذا الجهاز. انقر لفتح قائمة الأصناف منخفضة المخزون.")
_t("nt_try_closed", "Phần kiểm tra khi đã đóng app chạy được trên máy này.",
   "The check that runs while the app is closed works on this computer.",
   "يعمل الفحص الذي يجري أثناء إغلاق التطبيق على هذا الجهاز.")

_t("nt_card", "Thông báo Windows", "Windows notifications", "إشعارات ويندوز")
_t("nt_open", "Báo khi app đang mở", "Notify while the app is open", "إشعار أثناء فتح التطبيق")
_t("nt_open_hint", "Báo khi một món vừa sắp hết hoặc vừa hết, và khi sao lưu lỗi. Mỗi món chỉ báo một lần cho tới khi có hàng lại.",
   "When an item becomes low or runs out, and when a backup fails. Each item is reported once until it is restocked.",
   "عندما يصبح صنف منخفضًا أو ينفد، وعند فشل النسخ الاحتياطي. يُبلّغ عن كل صنف مرة واحدة حتى يُعاد تخزينه.")
_t("nt_closed", "Báo cả khi đã đóng app", "Notify when the app is closed too", "إشعار حتى عند إغلاق التطبيق")
_t("nt_closed_hint", "Windows chạy một lần kiểm tra ngắn khi bạn đăng nhập và lúc 9 giờ sáng mỗi ngày, rồi tắt ngay nếu không có gì. Báo nhiều nhất một lần mỗi ngày. Danh sách không có gì mới thì 3 ngày sau mới nhắc lại.",
   "Windows runs a short check when you sign in and at 9 AM every day, and it ends at once when there is nothing to say. At most one notification a day. A list with nothing new is repeated only after 3 days.",
   "يشغّل ويندوز فحصًا قصيرًا عند تسجيل الدخول وفي التاسعة صباح كل يوم، وينتهي فورًا إن لم يوجد جديد. إشعار واحد يوميًا على الأكثر. القائمة التي لا جديد فيها تُكرر بعد 3 أيام فقط.")
_t("nt_btn_open", "Thử thông báo", "Try a notification", "تجربة إشعار")
_t("nt_btn_closed", "Thử phần kiểm tra khi đóng app", "Try the check for a closed app", "تجربة الفحص عند إغلاق التطبيق")
_t("nt_sent", "Đã gửi. Thông báo sẽ hiện ở góc màn hình sau vài giây.", "Sent. It appears in the corner of the screen in a few seconds.",
   "أُرسل. سيظهر في زاوية الشاشة خلال ثوانٍ.")
_t("nt_not_seen", "Không thấy thông báo? Mở Cài đặt Windows, mục Hệ thống, Thông báo: bật thông báo cho Personal Warehouse và tắt chế độ Không làm phiền.",
   "Nothing appears? In Windows Settings, System, Notifications, allow Personal Warehouse and turn off Do not disturb.",
   "لا يظهر شيء؟ في إعدادات ويندوز، النظام، الإشعارات، اسمح لتطبيق Personal Warehouse وأوقف وضع عدم الإزعاج.")
_t("nt_fail", "Windows chưa hiện được thông báo: {0}", "Windows could not show the notification: {0}", "تعذر على ويندوز عرض الإشعار: {0}")
_t("nt_no_here", "Chỉ dùng được trong cửa sổ app trên Windows.", "Only works in the app window on Windows.", "يعمل فقط في نافذة التطبيق على ويندوز.")
_t("nt_no_other", "Chỉ dùng được trên Windows.", "Only works on Windows.", "يعمل على ويندوز فقط.")
_t("nt_no_store", "Bản cài từ Microsoft Store chưa làm được phần này. Bản cài từ file .exe thì dùng được.",
   "The Microsoft Store version cannot do this yet. The version installed from the .exe file can.",
   "لا تدعم نسخة متجر مايكروسوفت ذلك بعد. النسخة المثبتة من ملف ‎.exe تدعمه.")
_t("nt_no_source", "Chỉ dùng được khi app đã được cài vào máy, không dùng được khi chạy thẳng từ mã nguồn.",
   "Only works when the app is installed, not when it runs straight from its source code.",
   "يعمل فقط عند تثبيت التطبيق، وليس عند تشغيله مباشرة من الشيفرة المصدرية.")
_t("nt_closed_on", "Đã bật. App sẽ kiểm tra khi bạn đăng nhập Windows và mỗi ngày một lần.",
   "On. The check runs when you sign in to Windows and once a day.", "مُفعّل. يجري الفحص عند تسجيل الدخول إلى ويندوز ومرة يوميًا.")
_t("nt_closed_only_sign_in", "Đã bật, nhưng Windows không cho đặt lịch hằng ngày, nên app chỉ kiểm tra khi bạn đăng nhập.",
   "On, but Windows refused the daily schedule, so the check only runs when you sign in.",
   "مُفعّل، لكن ويندوز رفض الجدولة اليومية، لذا يجري الفحص عند تسجيل الدخول فقط.")
_t("nt_closed_only_daily", "Đã bật, nhưng Windows không cho chạy lúc đăng nhập, nên app chỉ kiểm tra mỗi ngày một lần.",
   "On, but Windows refused the check at sign-in, so it only runs once a day.",
   "مُفعّل، لكن ويندوز رفض الفحص عند تسجيل الدخول، لذا يجري مرة يوميًا فقط.")
_t("nt_closed_fail", "Windows không cho đăng ký phần kiểm tra này, nên công tắc vẫn tắt.",
   "Windows refused to register the check, so the switch stays off.", "رفض ويندوز تسجيل الفحص، لذا يبقى المفتاح مغلقًا.")
_t("nt_closed_left", "Đã tắt. Windows còn giữ một mục khởi động cũ, app sẽ xóa nó ở lần kiểm tra sau và không báo gì.",
   "Off. Windows still holds an old start entry; the next check removes it and shows nothing.",
   "مُعطّل. ما زال ويندوز يحتفظ بإدخال قديم؛ سيزيله الفحص التالي دون عرض شيء.")
