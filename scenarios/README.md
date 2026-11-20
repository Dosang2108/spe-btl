# TV3 – Kịch bản non-blocking và thí nghiệm

**Mục đề phụ trách:** 4 (giao tiếp non-blocking, các cơ chế asyncio); bước 7 (workload), bước 8 (chạy thí nghiệm); chạy GIL và không GIL.
**Review chéo:** TV4.

## Đã có sẵn trong folder

### 1. `channel.py`: Sender → Receiver, blocking vs non-blocking

- Job đến Sender theo Poisson(λ) và được chuẩn bị trong thời gian Exp(µp).
- Sender gửi MSG cho Receiver. Receiver có sức chứa K và xử lý trong thời gian Exp(µr). Buffer đầy thì tin bị bỏ.
- **blocking:** gửi xong phải chờ REPLY rồi mới làm job tiếp theo.
- **non-blocking:** gửi xong làm tiếp ngay; một tác vụ riêng thu REPLY. Như vậy việc nhận được tách khỏi việc xử lý, đúng mục 4.
- **Validation chính xác:**
    - non-blocking: định lý Burke cho M/M/1 → M/M/1/K;
    - blocking: M/G/1 với công thức Pollaczek–Khinchine.
- **Lệnh:** `python manage.py channel --lam 0.4 --K 3 --reps 10`

### 2. `fanout.py`: Client gửi song song N yêu cầu con, so sánh các cơ chế đề nêu

| Cơ chế | Cách phối hợp |
|---|---|
| `future` | gửi hết, rồi await từng future theo thứ tự gửi |
| `gather` | `asyncio.gather(..., return_exceptions=True)`, chờ đủ N rồi xử lý |
| `as_completed` | xử lý kết quả nào về trước |
| `taskgroup` | `asyncio.TaskGroup`; một tác vụ lỗi thì huỷ các tác vụ còn lại. Cần Python ≥ 3.11 |

- Có mất phản hồi (`p_loss`) và timeout theo thời gian mô phỏng (`timeout`).
- **Đo:** độ trễ, thời gian tới kết quả đầu tiên, tỉ lệ thất bại, công việc lãng phí ở server, mức bận CPU client.
- **Validation:** với N = 1, mọi cơ chế phải cho kết quả **giống hệt** nhau và khớp tandem M/M/1 → M/M/1.
- **Lệnh:** `python manage.py fanout --n 3 --p-loss 0.05 --timeout 8 --reps 10`

## Việc cần làm

- [ ] Đọc `sim/nbloop.py` và `sim/BUGS.md` trước khi sửa kịch bản. Không dùng `asyncio.sleep(x)` với x là giây thật, không dùng `asyncio.wait_for`.
- [ ] Viết mô tả mỗi cơ chế được ánh xạ sang mô hình hàng đợi như thế nào (một trang, đưa vào báo cáo).
- [ ] Bổ sung hai cơ chế đề nêu nhưng chưa có:
    - [ ] `asyncio.Runner`;
    - [ ] custom event loop (`asyncio.new_event_loop()`).
    - Kết quả mô phỏng phải **giống hệt** khi chỉ đổi cách khởi chạy; khác nhau chỉ ở thời gian chạy thật.
- [ ] Bước 7: mô tả workload gồm phân phối đến, thời gian phục vụ, N, `p_loss`, timeout. Mỗi tham số có đơn vị, miền giá trị và lý do chọn (lấy từ bảng ánh xạ của TV2).
- [ ] Chạy ma trận thí nghiệm do TV4 chốt:
    - `python manage.py matrix experiments/configs/channel_mode_x_load.json`
    - `python manage.py matrix experiments/configs/fanout_mechanisms.json`
- [ ] **GIL và không GIL:**
    1. Cài thêm bản free-threaded: bộ cài python.org cho Windows, chọn "Download free-threaded binaries". Lệnh chạy là `py -3.13t` hoặc `python3.13t.exe`.
    2. Chạy `python manage.py gil experiments/configs/gil_smoke.json --pythons "py -3.13" "py -3.13t"`.
    3. Kỳ vọng: metric mô phỏng **giống hệt** nhau (script báo ĐẠT); chỉ thời gian chạy thật khác. Nếu KHÔNG ĐẠT là có lỗi: mô phỏng đang phụ thuộc thời gian thật.
    4. Giải thích kết quả: asyncio chạy một luồng nên bỏ GIL gần như không giúp tốc độ, thậm chí chậm hơn vì chi phí của bản free-threaded. Muốn thấy khác biệt phải chạy nhiều lần mô phỏng song song bằng thread. Đây là một thí nghiệm có thể thêm nếu còn thời gian.
- [ ] (Nếu có điều kiện) Java Loom: hiện thực cùng kịch bản `fanout` bằng virtual threads để đối chiếu.

## Định nghĩa hoàn thành

Mỗi lần chạy có file riêng trong `results/raw/` (do script tạo). Bảng so sánh các cơ chế có KTC 95%. Kết quả GIL/no-GIL có cả kiểm tra "giống hệt" lẫn thời gian chạy.
