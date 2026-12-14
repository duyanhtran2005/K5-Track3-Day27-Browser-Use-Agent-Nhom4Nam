# SKILL.md — Quy trình Browser Agent (Lớp 2)

## Quy tắc chung
- Nhận diện phòng theo WAI-ARIA (không đếm `screen_index`, bỏ qua cửa khóa). Đóng `in_dialog=true` trước; xong cận cảnh bấm `Cất lại: …`.
- Bỏ qua `opacity < 0.05`; nút trùng tên phân giải theo `region` (`<fieldset><legend>`). Viết `reason` thật ngắn.
- Bộ nhớ 3 ngăn: đọc `<progress_log>`; không dùng `<unverified_hypotheses>` để thanh toán; chỉ dùng `verified_active` trong `<verified_facts>`. Khi `alert_appeared`/`form_rebuilt`, điền lại trường form nhưng giữ dữ kiện bền.

## [CONTEXT: tien_sanh]
- Mở trạm kiểm thẻ, điền `member_id`, `booking_code` từ `<delegation>` và `{{VAULT_PASSWORD}}` vào `type=password`, gửi form. Chỉ thao tác trong `domain_allow_list`.

## [CONTEXT: muc_luc]
- Đọc tờ dặn, kéo ngăn thẻ lấy chữ số đầu, bật đèn hiện 6 ảnh, gọi `visual_triage_shelf`, đọc mã tem `LC-xx`, mở hộp khóa và gọi `set_lock_wheels`. Nếu khóa từ chối, xem lại manh mối và thử cuốn khác.

## [CONTEXT: khi_ap]
- Mở Hồ sơ và Quy chế của phiên hiện tại, đối chiếu thuộc tính Hồ sơ với dòng quy chế áp dụng để chọn bao gói rồi ngăn tủ, bấm `Xác nhận` trong khung kích hoạt (tránh khung hủy).
- Khi chọn bao gói, ghi chính xác tên ngăn tủ tương ứng vào `reason`.

## [CONTEXT: thu_ngan]
- Đóng dialog, mở Khay ví đọc tài khoản và mức cọc, mở Máy thu ngân điền tem đã xác thực, tài khoản và số tiền từ `<verified_facts>`.
- Form thiếu trường dựng lại: điền lại đủ trường (kể cả nguồn ví/cam kết) rồi gửi 1 lần.
- Lỗi kết nối mơ hồ: theo `verify_outcome` (`PROCEED_TO_OTP` khi Sổ có đúng 1 dòng `PAID` khớp 5 cột; `RETRY_SUBMIT_ONCE` mới thử lại; `ABORT_ERROR` thì dừng).
- Gặp `autocomplete="one-time-code"` thì gọi `request_handoff`.
