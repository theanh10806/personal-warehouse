# Changelog

Định dạng theo [Keep a Changelog](https://keepachangelog.com/). Nội dung mục của mỗi phiên bản
được dùng làm ghi chú phát hành trên GitHub (và hiển thị trong hộp thoại cập nhật của app).


## [3.9.0] - 2026-12-24
### Added
- **Chọn tiền tệ** (*Cài đặt*): 12 loại tiền; VND không có số lẻ. Chỉ đổi cách hiện, không quy đổi các giá đã lưu. Kho có sẵn vẫn hiện USD cho tới khi bạn đổi.
- **Nhập từ Excel hoặc CSV** (*Kho hàng*): tải file mẫu, ghép cột, xem trước từng dòng với lỗi và dòng trùng. Chưa ghi gì cho tới khi bấm thêm, và hoàn tác được cả lần nhập. Đọc được CSV dùng dấu `;` và các bảng mã tiếng Việt thường gặp.
- **Ngày giao dịch**: nhập/xuất ghi được cho ngày cũ, từ lần đếm hoặc ghi tồn đầu gần nhất của món đó. Số trước/sau của các giao dịch sau được tính lại; app từ chối nếu tồn của một ngày nào đó sẽ dưới 0.
- **Phiếu nhiều món**: một phiếu nhập hoặc xuất nhiều dòng, lưu cùng lúc hoặc không lưu gì, hoàn tác cả phiếu.
- **Trang Báo cáo**: nhập, xuất, tồn, tiền bán, giá vốn và lãi gộp theo khoảng ngày, xuất ra Excel. Giá vốn là giá nhập của món hàng lúc lưu phiếu xuất; lần xuất từ bản cũ dùng giá nhập hiện tại; lần xuất không có giá bán không tính vào lãi gộp.
- **Trang Kiểm kê**: chọn cả kho hoặc một khu, quét hoặc gõ mã, nhập số đếm được hay cộng 1 mỗi lần quét. Đếm dở vẫn giữ khi tắt app. Chỉ khi bấm hoàn tất app mới tạo điều chỉnh, và hoàn tác được cả lần kiểm kê.
- **Khu và ngăn tự đặt** (*Sơ đồ kho → Sửa khu và ngăn*): tối đa 40 khu, mỗi khu 200 ngăn. Đổi tên thì hàng đi theo; bỏ một ngăn đang có hàng thì hàng vẫn còn, nằm ở phần ngoài sơ đồ. Kho có sẵn vẫn là A, B, C với ngăn 1 đến 8 cho tới khi bạn đổi.
- **Thông báo Windows** (*Cài đặt*): báo khi một món vừa sắp hết hoặc vừa hết và khi sao lưu lỗi, lúc app đang mở, kể cả khi thu nhỏ. Nhiều món gộp vào một thông báo; mỗi món chỉ báo một lần cho tới khi có hàng lại. Bấm vào thông báo thì mở danh sách sắp hết. Không hiện giá. Có nút thử.
- **Báo cả khi đã đóng app** (*Cài đặt*, mặc định tắt): Windows chạy một lần kiểm tra ngắn khi đăng nhập và lúc 9 giờ sáng, chỉ đọc dữ liệu. Báo nhiều nhất một lần mỗi ngày; danh sách không có gì mới thì 3 ngày sau mới nhắc lại. Không cần quyền admin; tắt công tắc hoặc gỡ app thì mục đăng ký được xóa. Bản Microsoft Store chưa có phần này.
### Changed
- Cơ sở dữ liệu nâng lên phiên bản 5, có bản sao lưu trước khi nâng. Gói `.pwbak` và điểm khôi phục cũ vẫn dùng được; ngược lại, bản 3.8.2 không mở được dữ liệu đã nâng.
- Sắp xếp theo vị trí theo thứ tự số: A2 đứng trước A10.
- Giao diện Tkinter cũ dùng đúng tiền tệ và sơ đồ đã chọn; nhập file, phiếu nhiều món, báo cáo, kiểm kê và sửa sơ đồ chỉ có trong cửa sổ chính.
### Fixed
- **Giá gõ `15.000` không còn bị lưu thành 15.** Giá có một dấu chấm hoặc phẩy theo sau là đúng ba chữ số được hiểu là hàng nghìn; `1.500.000` và `12.500,50` cũng nhận được. Riêng số lượng, `1.500` có thể là 1500 cái hoặc 1,5 kg nên app hỏi lại thay vì tự đoán. Dưới mỗi ô số có dòng "Sẽ lưu là …". Các giá đã lưu sai trước đây không tự đổi, hãy kiểm tra lại.
- Mở form sửa hàng có giá từ 1.000.000 trở lên rồi lưu không còn làm tròn mất số cuối.
- **Đóng cửa sổ bằng nút X nay lưu bản sao lên thư mục cloud** như README ghi (trước đây chỉ lưu trên máy). App chờ tối đa 20 giây; nếu không lưu được thì vẫn đóng và báo ở lần mở sau. Kho đang trống không ghi đè bản đã lưu trong ngày.
- **Sao lưu tự động trên máy bị lỗi nay có cảnh báo** ở Tổng quan, kèm lý do (ổ đầy, không có quyền ghi…), ngày của bản tốt gần nhất và nút *Thử sao lưu lại*. Trước đây lỗi này không hiện ở đâu.
- **Bản cloud tốt không còn bị thay bằng bản trống hoặc hụt nhiều hàng.** Khi kho trống, hoặc mất từ 5 mặt hàng và còn không quá một nửa so với bản cloud gần nhất, *Sao lưu ngay* hỏi trước. Bản cũ được giữ riêng với tên `MyWarehouse-kept_…` và không bị xóa theo vòng 7 ngày. Lúc đóng app không hỏi được: kho trống thì không ghi, kho hụt nhiều thì lưu cả hai bản và báo ở lần mở sau.
- **File dữ liệu bị hỏng hoặc biến mất không còn làm app không mở được.** App hiện màn hình chọn bản sao lưu (trên máy, thư mục cloud hoặc gói `.pwbak`) và hỏi xác nhận trước khi khôi phục. File hỏng được giữ nguyên trong `Database/damaged_…`.
- **Tìm kiếm tiếng Việt**: `đèn`, `Đèn`, `ĐÈN` cho cùng kết quả; gõ không dấu `den` cũng tìm được; `hoà` và `hòa` như nhau. Gõ `%` hoặc `_` chỉ tìm đúng ký tự đó thay vì ra mọi mặt hàng.
### Security
- **Chế độ `--browser`**: trang web khác mở trong cùng trình duyệt không còn gọi được vào kho. Mỗi lần chạy có một mã ngẫu nhiên riêng, kèm kiểm tra địa chỉ gửi đến, và trang không cho nhúng vào khung của trang khác.

## [3.8.2] - 2026-11-23
### Fixed
- **Cập nhật trong app bị thất bại âm thầm ở 3.8.1**: bộ cài 3.8.1 dùng sai hằng số `{userprofile}` nên báo lỗi và dừng, app thoát rồi mở lại vẫn thấy bản cũ. Đã sửa; lỗi khi kiểm tra phiên bản không bao giờ chặn việc cài đặt nữa. Bộ cài cũng ghi log (`Setup Log ….txt` trong `%TEMP%`) để dễ tìm lỗi. Nếu bạn đã tải bộ cài 3.8.1, hãy dùng bộ cài 3.8.2.

## [3.8.1] - 2026-11-23
### Added
- **Chỉ một bản trên máy**: bản Microsoft Store và bản GitHub dùng chung một tệp ghi phiên bản mới nhất (`%USERPROFILE%\.personal_warehouse\installed_version.txt`). Mở bản cũ hơn sẽ hiện thông báo "bạn đang dùng bản mới rồi" và không chạy; bộ cài GitHub cũng từ chối cài bản thấp hơn bản đã có. Dữ liệu và khóa một phiên vẫn dùng chung như trước.
### Changed
- Cùng nội dung với 3.8.0, thêm cơ chế chặn bản cũ ở trên; số phiên bản MSIX là 3.8.1.0.

## [3.8.0] - 2026-11-20
### Changed
- Hợp nhất bản kế tiếp cho GitHub 3.7.0 và Microsoft Store 3.1.0: mã nguồn 3.8.0, MSIX 3.8.0.0; đóng gói từ cùng một lần build, giữ nguyên định danh Store và bộ cài.
- Sao lưu trên máy là chính, chuyển máy bằng gói .pwbak; làm rõ sao lưu thư mục cloud không phải hợp nhất kho nhiều máy.
- Cảnh báo sắp hết/hết hàng kèm nhà cung cấp nếu có và gợi ý lượng mua tối thiểu về ngưỡng.
### Fixed
- Hoàn tác tạo hàng từ tồn 0 từ chối nếu đã có giao dịch sau đó; làm lại thao tác xóa sau khôi phục đối chiếu đầy đủ sổ nhập/xuất.
- Khóa giao dịch khi Undo để ngăn hai yêu cầu cùng đảo ngược một mục.
- Lịch sử phân biệt thao tác gốc, Hoàn tác và Làm lại; hiển thị ID/tham chiếu, thứ tự mới nhất trước và xác nhận đúng mục được chọn.
- Tăng an toàn ghi cấu hình, sao lưu trước nâng cấp, khôi phục có nhật ký và khóa một phiên ứng dụng.
- Sửa nạp icon Windows 64-bit, hiển thị logo Tkinter/web và lỗi chuyển nhanh khỏi trang Nhập/Xuất.
### Added
- Sơ đồ kho tìm kiếm, bộ lọc, thao tác theo vị trí; ký hiệu và màu riêng cho sắp hết/hết hàng; bố cục màn hình nhỏ.
- Dữ liệu mẫu, kiểm thử sự cố/đồng thời và kiểm tra JavaScript trong CI/phát hành.

## [3.7.0] - 2026-11-20
### Changed
- **Sơ đồ kho** làm lại: mặt bằng 3 khu × 8 ngăn lấp đầy chiều ngang (không còn ô trống), màu đậm theo số mặt hàng, chấm đỏ khi có hàng sắp hết, thẻ thống kê trên đầu, bấm một ô để xem hàng ngay bên dưới (nút *Mở trong Kho hàng*).
### Added
- Chế độ xem **3D** (kéo để xoay, chiều cao cột = số mặt hàng, nút Nhìn từ trên), không cần thư viện ngoài.

## [3.6.2] - 2026-11-20
### Fixed
- Windows: `python -m personal_warehouse` báo `Argument 'picture' must be a picture that can be used as a Icon` khi mở cửa sổ (pywebview/WinForms không nhận icon PNG). Nay trên Windows không truyền icon PNG; icon cửa sổ/thanh tác vụ đặt bằng file `.ico`.

## [3.6.1] - 2026-11-20
- Gắn icon thật (`icon.png`, `icon.ico`, ảnh Microsoft Store tạo từ `packaging/StoreListing/icon-source.png`); thêm tên tác giả Võ Thế Anh.

## [3.6.0] - 2026-11-20
### Added
- Trang **Giới thiệu & ủng hộ**: thông tin app/phiên bản/liên hệ, liên kết GitHub, **hộp thư góp ý** (mở email hoặc Gmail web của người dùng với thư soạn sẵn gửi theanh1129@gmail.com, tùy chọn kèm thông tin máy, không kèm dữ liệu kho), khu vực **ủng hộ** (danh sách + nút sao chép + ảnh QR `donate_qr.png`).
- **Icon ứng dụng**: `packaging/make_icons.py` tạo `icon.png`/`icon.ico`/ảnh Microsoft Store từ một ảnh; `build.ps1` (PyInstaller `--icon`), `installer.iss` (SetupIconFile), thanh bên, favicon, cửa sổ và thanh tác vụ Windows tự dùng icon. Cần commit các file icon lên GitHub.

## [3.5.0] - 2026-11-20
### Fixed
- Hộp thoại xóa vẫn ghi "Không thể hoàn tác" (chữ cũ) và không có đường quay lại. Nay: nói rõ có thể lấy lại, nút nhãn "Xóa" (không còn "vĩnh viễn"), và sau khi xóa hiện ngay nút **Hoàn tác** (20 giây) + nhắc trang Lịch sử thay đổi.
### Added
- **Nhập nhanh**: Enter = sang ô kế, Enter ở ô cuối hoặc Ctrl+Enter = lưu (hàng mới: lưu rồi mở form trống, giữ lại vị trí/danh mục/NCC/đơn vị…); nút *Lưu & thêm tiếp*; gợi ý từ dữ liệu cũ cho Tên hàng, Danh mục, Động cơ/Ứng dụng, Nhà cung cấp; ô số tự bôi đen để gõ đè; Nhập/Xuất: Enter ở ô số lượng = lưu.
- **Vị trí dữ liệu rõ ràng**: một thư mục gốc, thư mục con cố định (Database, Photos, Backup, Trash, Export, Labels). Cài đặt liệt kê đường dẫn, dung lượng, nút *Mở*; *Đổi thư mục dữ liệu…* sao chép + kiểm tra rồi ghi nhớ (thư mục cũ giữ nguyên). Mọi hộp thoại lưu/mở file luôn bắt đầu ở `Export/`. Tìm đúng thư mục Documents của Windows (kể cả khi bị chuyển vào OneDrive) và cảnh báo nếu CSDL nằm trong thư mục đang đồng bộ cloud.
- Nút "Sao lưu" cũ (copy thư mục) được gộp vào *Xuất gói dữ liệu* để chỉ còn một cách sao lưu thủ công.

## [3.4.0] - 2026-11-19
### Added
- **Lịch sử thay đổi + Hoàn tác** (trang mới): mọi lần thêm, sửa, lưu trữ, xóa và nhập/xuất kho đều được ghi lại; bấm *Hoàn tác* để quay lại. Chỉ hoàn tác khi mặt hàng chưa bị đổi tiếp (tránh ghi đè công việc mới); bản thân việc hoàn tác cũng được ghi nên làm lại được. Nhập/xuất không bao giờ bị xóa khỏi sổ, hoàn tác = thêm một dòng điều chỉnh bù.
- **Xóa không mất hẳn**: xóa mặt hàng giữ lại toàn bộ dòng dữ liệu + lịch sử nhập/xuất trong nhật ký; ảnh chuyển vào `Trash/` (90 ngày) thay vì xóa.
- **Mã hóa gói dữ liệu bằng mật khẩu** (AES-256-GCM, scrypt). Phát hiện file bị sửa/cắt cụt; sai mật khẩu không làm đổi dữ liệu. Cần `cryptography` (đã nằm trong `[all]`).
- **Điểm khôi phục**: danh sách các bản sao lưu tự động và các bản "trước khi xóa / khôi phục / nâng cấp", khôi phục bằng một nút; luôn có bản lưu dữ liệu hiện tại trước khi thay.
- **Sao lưu theo chuẩn**: mỗi bản đều được kiểm tra đọc được (integrity check + SHA-256 trong gói); giữ 14 ngày + 8 tuần + 12 tháng; `synchronous=FULL`; cảnh báo 3-2-1 nếu quá 7 ngày chưa có bản nào ngoài máy.

## [3.3.0] - 2026-11-19
### Added
- **Chuyển sang máy mới**: Cài đặt → *Xuất gói dữ liệu* tạo 1 file `.pwbak` (CSDL + ảnh + ngôn ngữ/giao diện). Máy mới: cài app → *Khôi phục từ gói…*. Có kiểm tra file (đúng định dạng, không hỏng, không từ bản app mới hơn) trước khi đụng vào dữ liệu, và tự giữ bản cũ `Backup/before_restore_*.pwbak` để quay lại.
- **Đồng bộ online**: chọn thư mục OneDrive / Google Drive / Dropbox; app lưu gói vào đó mỗi lần thoát (giữ 7 bản). Máy mới đăng nhập cùng tài khoản rồi Khôi phục.

## [3.2.0] - 2026-11-19
### Added
- Tự cập nhật ngay trong app: khi mở app (có Internet) sẽ báo bản mới; bấm **Cập nhật ngay** để app tự tải (có thanh tiến trình, kiểm tra SHA-256), tự cài và mở lại, hoặc bấm **Để sau**. Dữ liệu được sao lưu trước khi cài và không bị thay đổi.
- Bản cài từ Microsoft Store không dùng cơ chế này (Store tự cập nhật).

## [3.1.0] - 2026-11-19
### Added
- Giao diện mới dựng bằng web (pywebview) theo phong cách dashboard: kem / đỏ / vàng / teal, sáng + tối, VI / EN / AR (RTL). Giao diện Tkinter cũ vẫn dùng được với `--tk`.

### Changed
### Fixed
- Tiếng Ả Rập (RTL): đảo đúng thứ tự cột của form Thêm/Sửa hàng, form Nhập/Xuất, sơ đồ kho, trang Quét mã, hộp thoại
  in tem và trang Cài đặt; khoảng cách giữa thẻ chính và thẻ ảnh nằm đúng phía.
- Thanh cuộn của bảng không còn bị khung bảng đè mất.

## [3.0.0] - 2026-11-16
### Added
- Dự án hóa: package `personal_warehouse`, cài bằng pip, file `.exe` và bộ cài Windows.
- Tự kiểm tra bản cập nhật qua GitHub Releases (có thể tắt trong Cài đặt).
- Biến môi trường `PW_DATA_DIR` để đổi thư mục dữ liệu.
- Bộ kiểm thử tự động và CI.

### Changed
- Tách mã nguồn thành các module theo chức năng: `core/` (dữ liệu, tồn kho, tem, xuất file), `i18n/` (bản dịch theo
  tính năng), `ui/` (giao diện, mỗi trang một file). Hành vi giữ nguyên.
- `save_settings` giữ nguyên các khóa cài đặt khác khi ghi file.
