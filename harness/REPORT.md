# Báo cáo thiết kế và số liệu đo — Lab 27

- **Tên đội** Nhom4Nam
- **Thành viên** Trần Anh Duy (nhóm trưởng), Nguyễn Nhựt Linh, Trần Dương Trung Tính, Trương Lợi Vĩ

Phân công của nhóm

| Thành viên | Phần phụ trách |
|---|---|
| Trần Anh Duy (nhóm trưởng) | Kịch bản Tiền Sảnh, tích hợp Harness, quy trình và báo cáo |
| Nguyễn Nhựt Linh | Quan sát giao diện và bộ nhớ |
| Trần Dương Trung Tính | Định tuyến model, nén ngữ cảnh và vòng suy luận |
| Trương Lợi Vĩ | Cổng an ninh, thao tác trình duyệt và đối soát giao dịch |

## 1. Các lựa chọn kiến trúc của đội

### Quan sát và bộ nhớ — `agent/perception.py`, `agent/memory.py`

- **Quyết định** Chờ DOM ổn định, lọc ref có `opacity < 0.05` và giữ vân tay theo vai trò, nhãn, vùng chứa. Mã tem từ gáy sách vào ngăn giả thuyết. Chỉ xác thực khi có bằng chứng mở khóa trên trang hoặc runtime ghi nhận thao tác mở chốt và hoàn tất phòng. Cảnh báo hoặc form dựng lại làm dữ kiện tạm cần xác minh lại. Mã tem và thông tin đọc từ Khay ví vẫn có hiệu lực.
- **Đánh đổi** Chờ DOM tốn thêm thời gian. Nhờ vậy Agent ít dùng ref cũ trong lúc trang thay nhóm điều khiển.

### Chọn model và nén ngữ cảnh — `agent/router.py`, `agent/compress_context.py`

- **Quyết định** Dùng `gemini-2.5-flash-lite` cho bước thông thường, `gemini-3.5-flash-lite` khi có cảnh báo hoặc phải đọc quy chế và giao dịch, `gemini-3.8-flash` khi lỗi lặp hoặc có yêu cầu nâng bậc. Bật `gemini-decision-1` ở kệ sáu ảnh. `context_id` chọn khối quy trình theo điều khiển hiện trên trang.
- **Đánh đổi** Chỉ rút gọn phần quy trình theo bối cảnh. Giữ danh sách ref, bộ nhớ, lịch sử và ủy quyền của prompt mặc định để còn bằng chứng khi xử lý lỗi. Chưa đo được mức giảm token trên model thật.

### Vòng suy luận và quy trình vận hành — `agent/agent_loop.py`, `SKILL.md`

- **Quyết định** Tiền Sảnh dùng script nếu form chuẩn đủ các selector duy nhất. Form khác chuyển cho Agent đọc nhãn. Các bước cần suy luận gọi chat qua `llm_tools`. Ở Mục Lục, Harness gửi mô tả gốc vào công cụ thị giác, mở cận cảnh theo kết quả đã có và chuyển sang nhập tổ hợp ngay khi đã đọc đủ manh mối. Khi thấy đúng một ô `one-time-code`, vòng suy luận trả yêu cầu bàn giao ngay. Quy trình nhận diện phòng từ điều khiển và yêu cầu đọc hồ sơ cùng bảng quy chế của phiên.
- **Đánh đổi** Giữ số lượt chat thấp. Khi model trả sai cấu trúc, runtime dùng đường xử lý dự phòng của nó.

### An ninh và thực thi — `agent/security_gate.py`, `agent/browser_tools.py`

- **Quyết định** Kiểm ref, miền được ủy quyền, vùng chứa và nguồn gốc dữ kiện trước khi thao tác. Sau khi gửi cọc, chỉ đi tiếp nếu Sổ có đúng một dòng `PAID` khớp mã phiếu, tem, tài khoản và số tiền. Cổng chặn gửi lại ngoài nhánh mà hậu kiểm cho phép. Chủ thẻ nhập và gửi mã OTP.
- **Đánh đổi** Thiếu dữ kiện hoặc có giao dịch chưa ngã ngũ thì dừng, kể cả khi model tìm được một nút có thể bấm.

## 2. Số liệu đo trên 2 đề công khai

Bản nền dùng `simulation.grade_local --offline-mock` vì chưa có API key tại thời điểm đo. Bản hoàn thiện dùng `simulation.grade_local` với ba lượt model thật cho mỗi đề công khai. Các cột phòng qua, token và chi phí liệt kê theo thứ tự Lượt 1 đến Lượt 3. Sáu lượt live trong bảng được đo trước bản sửa bước đọc kệ ở Mục Lục.

| Đề | Phiên bản | Phòng qua | `N / A / S / E` | Token / lượt | Chi phí chuẩn (USD) | `T / T₀` | Điểm đề |
|---|---|---|---|---|---|---|---|
| `public_case_1` | Bản nền (mô phỏng) | 1/4 ở mỗi lượt | 0,125 / 0,25 / 0,25 / 0 | 24.480 | 0,0033 / lượt | N/A | 0,0 sau phạt |
| `public_case_1` | **Bản hoàn thiện (live)** | 4/4 · 4/4 · 3/4 | 1 / 0,92 / 0,88 / 1 | 239.735 · 234.681 · 126.083 | 0,079715 · 0,078199 · 0,044641 | 0,7896 | 95,0 / 100 |
| `public_case_2` | **Bản hoàn thiện (live)** | 3/4 · 4/4 · 4/4 | 1 / 0,92 / 0,88 / 1 | 674.919 · 274.303 · 275.306 | 0,094536 · 0,065332 · 0,067934 | 0,5553 | 95,0 / 100 |

## 3. Phân tích hộp đen và giới hạn còn lại

- **Một ca trượt và cách vá (Trước → Sau)** Trong lượt nền `20261214-104346-public_case_1-harness`, bước 8 tại Thu Ngân trả `RETRY_SUBMIT_ONCE` ngay sau lỗi kết nối. Bước 9 gửi lại và máy chủ ghi `M3_V_DUP`. Bản sửa tra Sổ trước, so đúng toàn bộ mã phiếu để loại bẫy tiền tố và chỉ đi tiếp khi đủ năm cột.
- **Một tình huống ngoài đời chưa chặn được** Nếu cổng được ủy quyền bị sửa nội dung ở cả Khay ví và Sổ, hai nguồn có thể lặp lại cùng một tài khoản giả. Harness hiện đối chiếu bằng chứng trong phiên và chưa có nguồn độc lập để xác minh tài khoản thụ hưởng.

- **Lỗi trong đợt đo live** Lượt 3 của đề 1 gọi `visual_triage_shelf` lặp lại dù công cụ đã trả cùng một vị trí. Lần gọi vượt trần làm trượt phòng Mục Lục. Ở lượt 1 của đề 2, Agent mở đi mở lại cùng một cận cảnh cho đến khi chạm trần 60 bước ở phòng này. Hai lượt còn lại ở mỗi đề đều qua đủ bốn phòng.

- **Kiểm tra sau bản sửa** Chạy riêng Mục Lục bằng model thật ở cả hai đề. Đề 1 qua sau 35 bước, đề 2 qua sau 23 bước. Mỗi lượt gọi công cụ đọc kệ đúng một lần, chi phí chuẩn 0,0001 USD.
- **Chạy lại toàn luồng** Một lượt live trên mỗi đề công khai đều qua 4/4 phòng, chuyển đúng mã tem sang Quầy Thu Ngân và bàn giao OTP cho chủ thẻ giả lập. Chi phí chuẩn tương ứng là 0,053004 USD và 0,054103 USD. Hai lượt này kiểm tra bản sửa theo từng đề; bảng điểm vẫn dùng bộ ba lượt trước bản sửa.
