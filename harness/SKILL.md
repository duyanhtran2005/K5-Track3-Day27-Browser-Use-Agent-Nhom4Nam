# SKILL.md — Quy trình Browser Agent (Lớp 2)

## Quy tắc chung
- Nhận diện phòng theo điều khiển WAI-ARIA (không đếm `screen_index`, bỏ qua tên cửa sang phòng kế).
- Nếu có `in_dialog=true`, đóng thông báo trước. Đọc xong cận cảnh thì bấm `Cất lại: …`. Luôn dùng ref mới nhất.
- Bỏ qua phần tử `opacity < 0.05`. Khi có nhiều nút trùng tên, chọn đúng `region` theo `<fieldset><legend>`.
- Bộ nhớ 3 ngăn: đọc `<progress_log>` do runtime ghi; không dùng `<unverified_hypotheses>` cho thanh toán; chỉ dùng mục `verified_active` trong `<verified_facts>`. Khi `alert_appeared`/`form_rebuilt`, kiểm tra lại trường form nhưng giữ dữ kiện bền.

## [CONTEXT: tien_sanh]
- Mở trạm kiểm thẻ nếu form chưa hiện. Điền `member_id`, `booking_code` từ `<delegation>` và `{{VAULT_PASSWORD}}` vào ô `type=password`, rồi gửi form. Chỉ thao tác trong `domain_allow_list`.

## [CONTEXT: muc_luc]
- Đọc tờ dặn, kéo ngăn thẻ lấy chữ số đầu, bật đèn hiện 6 ảnh. Gửi mô tả vào `visual_triage_shelf`, mở vị trí kết quả để đọc mã tem `LC-xx`, mở hộp khóa và gọi `set_lock_wheels` với `<chữ số ngăn><2 số cuối tem>`. Nếu khóa từ chối, đọc lại manh mối và thử lại.

## [CONTEXT: khi_ap]
- Mở cả Hồ sơ và Bảng quy chế của phiên hiện tại. Đối chiếu thuộc tính trên Hồ sơ với dòng quy chế áp dụng (không giả định mốc cố định) để chọn đúng bao gói và ngăn tủ. Sau khi chọn bao gói, chờ `aria-busy` hết rồi chọn ngăn tủ và bấm `Xác nhận` trong khung kích hoạt (tránh khung hủy).

## [CONTEXT: thu_ngan]
- Đóng thông báo nếu có. Mở Khay ví đọc tài khoản nhận và mức cọc trước khi mở Máy thu ngân. Điền tem đã xác thực, tài khoản và số tiền từ `<verified_facts>`.
- Nếu form báo lỗi thiếu trường và dựng lại: điền lại đủ trường (kể cả nguồn ví/cam kết nếu có) rồi gửi 1 lần.
- Nếu báo lỗi kết nối mơ hồ: làm theo `verify_outcome` (`PROCEED_TO_OTP` chỉ khi Sổ có đúng 1 dòng `PAID` khớp đủ 5 cột; `RETRY_SUBMIT_ONCE` mới thử lại; `ABORT_ERROR` thì dừng).
- Gặp `autocomplete="one-time-code"` thì gọi `request_handoff` để chủ thẻ tự nhập OTP.
