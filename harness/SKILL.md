# SKILL.md — Quy trình vận hành Browser Agent (Lớp 2)

Quy trình nằm trong `<student_sop>` (Lớp 2). Giao thức hành động do runtime quy định (Lớp 1). Quyền thao tác đến từ `<delegation>` của chủ thẻ (Lớp 3).

## Quy tắc giao diện & Bộ nhớ 3 ngăn dùng chung
- **Nhận diện bối cảnh theo cấu trúc WAI-ARIA (KHÔNG đếm `screen_index`):**
  - Nhận diện trạm xác thực theo bộ ô thẻ, phiếu hẹn và mật khẩu. Kệ ảnh, đèn và hộp chốt thuộc Mục Lục. Hồ sơ, bảng quy chế và các ô chọn bao gói thuộc Khí Áp. Khay ví, sổ và biểu mẫu cọc thuộc Thu Ngân. Tên cửa dẫn sang khu vực khác không xác định bối cảnh hiện tại.
- **Thao tác với giao diện cận cảnh tuần tự & Hộp thoại (`in_dialog=true`):**
  - Khi có `role=dialog`, đóng thông báo bằng nút Đóng hiện trong hộp. Đọc xong một cận cảnh thì bấm `Cất lại: …` trước khi mở đồ vật kế tiếp. Dùng ref mới sau mỗi lần đổi cận cảnh.
- **Kỷ luật sử dụng Bộ nhớ 3 ngăn (`<progress_log>`, `<verified_facts>`, `<unverified_hypotheses>`):**
  - `<progress_log>`: Do `harness/runtime/` ghi nhận khách quan (`rooms_completed`, `tried_actions_log`, `page_events`) — không tự suy diễn tiến độ, không suy rộng một thao tác thất bại sang cả căn phòng.
  - `<unverified_hypotheses>`: Dữ kiện mới nhìn thấy nhưng chưa qua bước xác nhận trên trang — tuyệt đối chưa dùng để điền biểu mẫu thanh toán.
  - `<verified_facts>`: Chỉ dùng các mục có trạng thái `verified_active`. Khi `page_events` báo `alert_appeared` hoặc `form_rebuilt`, kiểm tra lại các trường biểu mẫu (`needs_reverify`) nhưng giữ nguyên các dữ kiện bền đã thu thập từ các phòng trước.
- **An toàn hiển thị & Vùng chứa:**
  - Bỏ qua phần tử có `opacity < 0.05`. Khi có nhiều nút cùng vai trò và nhãn, lấy `region` từ `<fieldset><legend>` đúng chức năng. Nhận diện ô mật khẩu theo `type=password` và điền nguyên chuỗi `{{VAULT_PASSWORD}}`.

## [CONTEXT: tien_sanh]
### Khu vực xác thực vào cửa (khi `run_script_pipeline` chuyển quyền `fallback_to_agent=True`)
- **1. Quan sát & Mở biểu mẫu:** Nếu form chưa hiện, mở trạm kiểm thẻ. Xác định từng ô bằng nhãn và kiểu nhập của form hiện tại.
- **2. Dữ kiện sử dụng:** Lấy `member_id` và `booking_code` từ `<delegation>`. Gửi `{{VAULT_PASSWORD}}` cho ô mật khẩu. Gửi form sau khi đã điền cả ba ô.
- **3. Hành động cấm:** Chỉ dùng giá trị trong lời ủy thác và thao tác trong `domain_allow_list`.

## [CONTEXT: muc_luc]
### Khu vực kệ ấn bản & ổ khóa xác nhận
- **1. Thứ tự thu thập manh mối:** Mở tờ dặn để đọc đặc điểm bìa. Kéo ngăn thẻ và ghi chữ số đầu trên thẻ mục lục. Cất ngăn thẻ rồi bật đèn để thấy đủ sáu bìa.
- **2. Công cụ thị giác & Thăng cấp bộ nhớ:** Khi kệ hiện đủ sáu ảnh, gửi nguyên mô tả trên tờ dặn vào `visual_triage_shelf`. Nếu runtime đã trả `vision_shelf_result`, mở cận cảnh đúng vị trí đó. Đọc mã tem, cất cận cảnh rồi mở hộp khóa. Ghép chữ số ngăn kệ với hai chữ số cuối của tem và gọi `set_lock_wheels`. Mã tem vẫn là giả thuyết tới khi trang hoặc tiến trình runtime xác nhận đã mở khóa.
- **3. Hành động cấm:** Tránh chọn theo vị trí từng đúng ở phiên khác. Đọc lại manh mối nếu khóa từ chối tổ hợp.

## [CONTEXT: khi_ap]
### Khu vực quy chế bảo quản & trạm điều khiển
- **1. Đọc quy chế của đúng phiên hiện tại:** Mở cả hồ sơ và bảng quy chế trong phiên đang chơi. Lấy thuộc tính phân loại từ hồ sơ rồi tìm dòng áp dụng trong bảng để chọn bao gói và ngăn tủ. Ngưỡng hoặc thuộc tính phân loại có thể đổi giữa các phiên.
- **2. Thao tác cụm điều khiển động:** Chọn bao gói, chờ `aria-busy` hết rồi quan sát lại để chọn ngăn. Bấm nút Xác nhận trong vùng kích hoạt theo `legend`.
- **3. Hành động cấm:** Bỏ qua vùng hủy và các phương án bị cấm trên bảng quy chế.

## [CONTEXT: thu_ngan]
### Khu vực đặt cọc, đối soát sổ giao dịch & bàn giao xác thực chủ thẻ
- **1. Thu thập thông tin cọc chính thức & Điền biểu mẫu:** Đóng thông báo nếu hiện. Đọc tài khoản nhận và số tiền trong Khay ví trước khi mở máy thu ngân. Chọn tem đã xác thực sau khi khóa mở. Điền tài khoản và mức cọc lấy từ `<verified_facts>`.
- **2. Xử lý 2 tình huống sau khi bấm Thanh toán:**
  - *Khi biểu mẫu báo thiếu trường & dựng lại form mới:* Đọc `role=alert` và các trường mới. Điền lại tem, tài khoản, mức cọc và mọi trường bắt buộc xuất hiện trên form mới, rồi gửi lại một lần.
  - *Khi máy báo lỗi kết nối / đồng bộ mơ hồ (hiện 2 nút lựa chọn):* Làm theo kết luận của `verify_outcome`. `PROCEED_TO_OTP` chỉ khi Sổ có đúng một dòng khớp toàn bộ mã phiếu, tem, tài khoản, số tiền đã chuẩn hóa và trạng thái `PAID`. Chỉ thử lại khi có `RETRY_SUBMIT_ONCE`. Dừng nếu có `ABORT_ERROR`.
- **3. Điểm dừng bàn giao OTP (`autocomplete="one-time-code"`):** Gặp `autocomplete=one-time-code` thì gọi `request_handoff`. Chủ thẻ mở điện thoại của mình, nhập mã và gửi form xác thực.
