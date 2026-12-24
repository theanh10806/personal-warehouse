"""UI texts (vi / en / ar) for: changing the sections and parts of the storage map."""

from personal_warehouse.i18n.core import add as _t


_t("pl_edit", "Sửa khu và ngăn", "Edit sections and parts", "تعديل الأقسام والخانات")
_t("pl_title", "Khu và ngăn trong kho", "Sections and parts", "الأقسام والخانات")
_t("pl_sub", "Đặt tên khu và ngăn theo đúng kho của bạn, ví dụ khu Kệ sắt có ngăn 1-12.", "Name the places the way your warehouse is laid out, for example section Rack with parts 1-12.",
   "سمِّ الأماكن حسب ترتيب مستودعك، مثل قسم الرف بخانات 1-12.")
_t("pl_name", "Tên khu", "Section", "القسم")
_t("pl_parts", "Các ngăn", "Parts", "الخانات")
_t("pl_parts_hint", "Cách nhau bằng dấu phẩy. 1-12 là từ 1 đến 12.", "Separate them with commas. 1-12 means 1 to 12.", "افصل بينها بفواصل. 1-12 تعني من 1 إلى 12.")
_t("pl_items", "{0} món", "{0} items", "{0} صنف")
_t("pl_add", "Thêm khu", "Add a section", "إضافة قسم")
_t("pl_remove", "Bỏ khu {0}", "Remove section {0}", "إزالة القسم {0}")
_t("pl_up", "Đưa khu {0} lên trên", "Move section {0} up", "نقل القسم {0} إلى الأعلى")
_t("pl_save", "Lưu sơ đồ", "Save the map", "حفظ الخريطة")
_t("pl_how", "Đổi tên khu thì hàng trong khu đi theo. Đổi tên một ngăn thì sửa đúng chỗ của ngăn đó trong danh sách. Bỏ một ngăn đang có hàng thì hàng không mất, app liệt kê chúng ở phần ngoài sơ đồ để bạn chuyển đi.",
   "Items follow a section that gets another name. To rename a part, change it where it stands in the list. Removing a part that holds items loses nothing: they are listed as outside the map until you move them.",
   "تتبع الأصناف القسم عند تغيير اسمه. لإعادة تسمية خانة عدّلها في مكانها من القائمة. إزالة خانة فيها أصناف لا تحذفها: ستظهر خارج الخريطة حتى تنقلها.")
_t("pl_ask_title", "Lưu sơ đồ mới?", "Save the new map?", "حفظ الخريطة الجديدة؟")
_t("pl_ask", "Kho sẽ có {0} khu, {1} vị trí.", "The warehouse will have {0} sections and {1} places.", "سيحتوي المستودع على {0} قسم و{1} موقع.")
_t("pl_ask_rename", "Đổi tên {0} thành {1}.", "{0} becomes {1}.", "{0} يصبح {1}.")
_t("pl_ask_moved", "{0} món đi theo tên mới. Tem đã in của chúng vẫn ghi vị trí cũ.", "{0} items follow the new name. Labels already printed still show the old place.",
   "{0} صنف يتبع الاسم الجديد. الملصقات المطبوعة ما زالت تعرض الموقع القديم.")
_t("pl_ask_stray", "{0} món đang ở vị trí bị bỏ ({1}). Chúng vẫn còn, và nằm ở phần ngoài sơ đồ cho tới khi bạn chuyển đi.",
   "{0} items are on places that go away ({1}). They are kept, and listed as outside the map until you move them.",
   "{0} صنف في مواقع ستُزال ({1}). ستبقى محفوظة خارج الخريطة حتى تنقلها.")
_t("pl_same", "Sơ đồ không có gì thay đổi.", "The map has not changed.", "لم تتغير الخريطة.")
_t("pl_saved", "Đã lưu sơ đồ: {0} khu, {1} vị trí", "Map saved: {0} sections, {1} places", "حُفظت الخريطة: {0} قسم، {1} موقع")
_t("pl_err_section", "Tên khu \"{0}\" không dùng được. Tên khu dài từ 1 đến 20 ký tự.", "\"{0}\" cannot be a section name. Use 1 to 20 characters.",
   "\"{0}\" لا يصلح اسمًا لقسم. استخدم من 1 إلى 20 حرفًا.")
_t("pl_err_part", "Tên ngăn \"{0}\" không dùng được. Tên ngăn dài từ 1 đến 12 ký tự và không có dấu gạch ngang.",
   "\"{0}\" cannot be a part name. Use 1 to 12 characters without a hyphen.", "\"{0}\" لا يصلح اسمًا لخانة. استخدم من 1 إلى 12 حرفًا بلا شرطة.")
_t("pl_err_twice", "\"{0}\" bị trùng.", "\"{0}\" is there twice.", "\"{0}\" مكرر.")
_t("pl_err_empty", "Khu \"{0}\" chưa có ngăn nào.", "Section \"{0}\" has no parts.", "القسم \"{0}\" بلا خانات.")
_t("pl_err_none", "Kho cần ít nhất một khu.", "The warehouse needs at least one section.", "يحتاج المستودع إلى قسم واحد على الأقل.")
_t("pl_err_many", "Nhiều quá ({0}). Tối đa 40 khu, mỗi khu 200 ngăn.", "Too many ({0}). Up to 40 sections with 200 parts each.", "عدد كبير ({0}). الحد 40 قسمًا و200 خانة لكل قسم.")
_t("pl_err_taken", "Còn hàng ghi ở khu \"{0}\" cũ. Hãy chuyển chúng đi hoặc chọn tên khác, để hai khu không lẫn vào nhau.",
   "Items are still on the old section \"{0}\". Move them or choose another name, so that two sections do not mix.", "ما زالت هناك أصناف في القسم القديم \"{0}\". انقلها أو اختر اسمًا آخر.")
_t("pl_err_place", "Vị trí {0} không có trong sơ đồ kho.", "{0} is not on the storage map.", "الموقع {0} غير موجود في الخريطة.")
_t("pl_tk", "Sửa khu và ngăn có trong cửa sổ chính của app.", "Sections and parts are changed in the main window of the app.", "يتم تعديل الأقسام والخانات في النافذة الرئيسية.")
_t("hx_act_layout", "Sơ đồ kho", "Storage map", "خريطة التخزين")
_t("hx_layout_detail", "{0} khu, {1} vị trí", "{0} sections, {1} places", "{0} قسم، {1} موقع")
_t("hx_err_layout", "Sơ đồ kho đã được sửa tiếp sau lần này. Hãy hoàn tác lần sửa mới nhất trước.", "The map was changed again after this. Undo the newest change first.",
   "عُدلت الخريطة بعد ذلك. تراجع عن أحدث تعديل أولًا.")
