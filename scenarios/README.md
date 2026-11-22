# TV3 – Client asyncio, workload và kịch bản non-blocking

**Mục đề phụ trách:** 4 (giao tiếp non-blocking, các cơ chế asyncio); bước 4, 5, 7 (tham số workload, factor, workload).
**Review chéo:** TV2 duyệt phần của TV3; TV3 duyệt phần của TV4.

## Đã có sẵn trong folder

### 0. `loadgen.py`: client open-loop cho 5 mô hình runtime (kịch bản chính của BTL)

- Request gốc đến theo Poisson(λ) (request/ms); mỗi request là **một tác vụ asyncio** riêng, client không chờ request trước (open-loop).
- Client lấy mẫu nhu cầu tài nguyên của từng request (CPU: Exp khi `cpu_cv2 = 1`, hyperexponential H2 cân bằng khi `cpu_cv2 > 1` bằng luồng riêng `cpu_branch`; thời gian I/O, loại I/O `db` / `http` / `fs`), nên **cùng seed thì cùng workload** cho mọi runtime; chỉ mô hình server khác (`models/runtimes/`).
- Mỗi request gọi `calls` lời gọi con; cách phối hợp chọn bằng `mech`: `future`, `gather`, `as_completed`, `taskgroup` (TaskGroup huỷ lời gọi anh em khi một lời gọi lỗi).
- Hoàn tất của lời gọi con là một Future; timeout tính bằng **thời gian mô phỏng**.
- Khởi chạy bằng `--launcher run | runner | custom` (`asyncio.run`, `asyncio.Runner`, `asyncio.new_event_loop`); cùng seed cho kết quả giống hệt (test).
- Kết quả mỗi lần chạy: goodput `X`, độ trễ mean/p95/p99, tỉ lệ timeout / từ chối / lỗi, số request còn dở, mức bận và độ dài hàng chờ từng trạm (định nghĩa trong `analysis/metrics.md`).
- **Lệnh:** `python manage.py runtime --runtime all --lam 0.9 --reps 3` (mặc định đọc workload và tham số runtime từ `experiments/configs/runtime_compare_v2.json`, nên chạy tay cùng cấu hình với thí nghiệm; ghi đè bằng cờ, ví dụ `--io-mean 200 --cpu-cv2 10`; `--config experiments/configs/runtime_compare.json` là v1 không chia thời gian; `--config none` để dùng mặc định của `registry.py`); thí nghiệm: `python manage.py matrix experiments/configs/runtime_compare_v2.json`.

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

## Các cơ chế cần so sánh (theo câu trả lời của thầy trên diễn đàn, 12/11/2026)

Thầy liệt kê các luồng xử lý khi một thao tác giao tiếp bị tạm dừng (non-blocking). Nhóm coi đây là danh sách cơ chế phải mô phỏng và so sánh. Thầy cũng nhấn mạnh: hệ điều hành chỉ cho phép tạm dừng I/O, còn **tính đúng và nhất quán là trách nhiệm của tầng ứng dụng**.

| Cơ chế thầy nêu | Trạng thái | Nơi làm / gợi ý mô hình |
|---|---|---|
| **Multi-thread**: mỗi luồng xử lý mới chạy trên một thread | chưa có | Mô hình: pool c thread, thread bị **giữ** trong lúc chờ I/O, giống `blocking` của `channel.py` nhưng có c thread. Dùng `SimResource(capacity=c)` |
| **Event-driven, callback**: đăng ký callback, event loop gọi khi I/O xong | chưa có dạng thuần | Callback chạy ngay trong `on_message`, không có `await`; các bước nối tiếp bằng callback lồng nhau ("callback hell") |
| **Futures / promises**: placeholder cho kết quả sẽ có | có | `fanout.py`, `mech="future"` |
| **Event loop pub/sub**: một vòng lặp nghe socket, `send()`/`recv()`, phân phát cho handler | chưa có | Một LP "loop" nhận mọi tin, tra bảng `topic -> handler` rồi gọi handler. So sánh với việc mỗi tác vụ tự `recv` |
| **Coroutine asyncio**: `async`/`await`, event loop tạm dừng và tiếp tục coroutine | có | `fanout.py`: `gather`, `as_completed`, `taskgroup` |
| `StreamReader` / `StreamWriter` | chưa có | Mô phỏng một kênh stream hai đầu: writer ghi vào buffer có giới hạn (backpressure khi đầy, giống `drain()`), reader `await` đọc theo thứ tự |
| `asyncio.run()` / `asyncio.Runner` / custom event loop | có | `sim/launch.py`, `loadgen.py --launcher`; test kết quả giống hệt giữa ba cách |

## Việc cần làm

- [ ] Đọc `sim/nbloop.py` và `sim/BUGS.md` trước khi sửa kịch bản. Không dùng `asyncio.sleep(x)` với x là giây thật, không dùng `asyncio.wait_for`.
- [ ] Viết mô tả mỗi cơ chế được ánh xạ sang mô hình hàng đợi như thế nào (một trang, đưa vào báo cáo).
- [ ] Bổ sung các cơ chế còn thiếu trong bảng trên. Mỗi cơ chế là một giá trị mới của tham số cơ chế, chạy trên **cùng workload và cùng seed** để so sánh cặp:
    - [ ] multi-thread (pool c thread, thread bị giữ khi chờ I/O); thêm c làm factor;
    - [ ] callback thuần (event-driven);
    - [ ] event loop pub/sub với `send()`/`recv()`;
    - [ ] kênh `StreamReader` / `StreamWriter` có backpressure;
    - [x] khởi chạy bằng `asyncio.Runner` và bằng custom event loop (`asyncio.new_event_loop()`). Kết quả mô phỏng **giống hệt** khi chỉ đổi cách khởi chạy (`tests/test_runtimes.py`); chỉ thời gian chạy thật khác.
    - DoD mỗi cơ chế: có ít nhất một ca validation. Ví dụ multi-thread với N = 1 phải khớp M/M/c; callback, pub/sub và coroutine với cùng tham số phải cho cùng thông lượng.
- [ ] Bước 7: mô tả workload gồm phân phối đến, thời gian phục vụ, N, `p_loss`, timeout. Mỗi tham số có đơn vị, miền giá trị và lý do chọn (lấy từ bảng ánh xạ của TV2).
- [ ] Chạy ma trận thí nghiệm do TV4 chốt:
    - `python manage.py matrix experiments/configs/channel_mode_x_load.json`
    - `python manage.py matrix experiments/configs/fanout_mechanisms.json`
- [ ] **GIL và không GIL:**
    1. Cài thêm bản free-threaded: bộ cài python.org cho Windows, chọn "Download free-threaded binaries". Lệnh chạy là `py -3.13t` hoặc `python3.13t.exe`.
    2. Chạy `python manage.py gil experiments/configs/gil_smoke.json --pythons "py -3.13" "py -3.13t"`.
    3. Kỳ vọng: metric mô phỏng **giống hệt** nhau (script báo ĐẠT); chỉ thời gian chạy thật khác. Nếu KHÔNG ĐẠT là có lỗi: mô phỏng đang phụ thuộc thời gian thật.
    4. Giải thích kết quả: asyncio chạy một luồng nên bỏ GIL gần như không giúp tốc độ, thậm chí chậm hơn vì chi phí của bản free-threaded. Lần chạy thử `gil_smoke` trên Python 3.13 / 3.13t cho thấy đúng như vậy.
    5. **GIL chỉ có ý nghĩa thật với cơ chế multi-thread.** Khi bỏ GIL, các thread chạy song song thật. Thí nghiệm đề xuất: cùng một tác vụ thật (một phần tính toán CPU cộng một phần chờ I/O), chạy bằng thread pool và bằng coroutine asyncio, dưới GIL và không GIL; đo thông lượng và độ trễ theo **thời gian thật**.
    6. Trong báo cáo phải tách rõ hai loại kết quả:
        - metric **mô phỏng** của các cơ chế: thời gian mô phỏng, không phụ thuộc GIL;
        - hiệu năng **chạy thật** dưới GIL và không GIL: thời gian thật.
- [ ] Bước 4, 5, 7: bảng tham số workload của `loadgen.py` (λ, `cpu_mean`, `cpu_cv2`, `io_mean`, `p_fs`, `p_db`, `post_frac`, timeout, số worker cluster, kích thước pool libuv) với đơn vị, miền giá trị, lý do chọn. Bản đầu của tham số runtime nằm trong `models/runtimes/README.md`.
- [ ] Phần A (`bench/README.md`): đo dịch vụ mẫu trên Python asyncio, Node.js, Bun để có thời gian phục vụ thật, rồi điền `cpu_scale`, `io_scale`.

## Định nghĩa hoàn thành

Mỗi lần chạy có file riêng trong `results/raw/` (do script tạo). Bảng so sánh các cơ chế có KTC 95%. Kết quả GIL/no-GIL có cả kiểm tra "giống hệt" lẫn thời gian chạy.
