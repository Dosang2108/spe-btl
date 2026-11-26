# scenarios – Client, workload và kịch bản non-blocking

## Nội dung

### 0. `loadgen.py`: client open-loop cho 5 mô hình runtime (kịch bản chính của BTL)

- Request gốc đến theo Poisson(λ) (request/ms); mỗi request là **một tác vụ asyncio** riêng, client không chờ request trước (open-loop).
- Client lấy mẫu nhu cầu tài nguyên của từng request (CPU: Exp khi `cpu_cv2 = 1`, hyperexponential H2 cân bằng khi `cpu_cv2 > 1` bằng luồng riêng `cpu_branch`; thời gian I/O, loại I/O `db` / `http` / `fs`), nên **cùng seed thì cùng workload** cho mọi runtime; chỉ mô hình server khác (`models/runtimes/`).
- Mỗi request gọi `calls` lời gọi con; cách phối hợp chọn bằng `mech`: `future`, `gather`, `as_completed`, `taskgroup` (TaskGroup huỷ lời gọi anh em khi một lời gọi lỗi).
- Hoàn tất của lời gọi con là một Future; timeout tính bằng **thời gian mô phỏng**.
- Khởi chạy bằng `--launcher run | runner | custom` (`asyncio.run`, `asyncio.Runner`, `asyncio.new_event_loop`); cùng seed cho kết quả giống hệt (test).
- Kết quả mỗi lần chạy: goodput `X`, độ trễ mean/p95/p99, tỉ lệ timeout / từ chối / lỗi, số request còn dở, mức bận và độ dài hàng chờ từng trạm (định nghĩa trong `analysis/metrics.md`).
- **Lệnh:** `python manage.py runtime --runtime all --lam 0.9 --reps 3` (mặc định đọc workload và tham số runtime từ `experiments/configs/runtime_compare_v2.json`, nên chạy tay cùng cấu hình với thí nghiệm; ghi đè bằng cờ, ví dụ `--io-mean 200 --cpu-cv2 10`; `--config none` để dùng mặc định của `registry.py`); thí nghiệm: `python manage.py matrix experiments/configs/runtime_compare_v2.json`.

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

### 3. `mechanisms.py`: callback thuần, pub/sub, StreamReader/StreamWriter

- **callback:** server thuần event-driven, mọi xử lý nằm trong callback gọi khi event đến. Validation: M/M/1.
- **pubsub:** Publisher gửi cho Broker, Broker chuyển tiếp cho mọi subscriber của topic. Validation: nhận đủ, đúng thứ tự, độ trễ bằng 2 x độ trễ mạng.
- **stream:** `write` + `drain()` phía gửi, `readexactly` phía nhận, băng thông B và ngưỡng high-water gây backpressure. Validation: thông lượng = min(B / s, mu_c).
- **Lệnh:** `python manage.py mechanisms callback --lam 0.8 --mu 1`, `python manage.py mechanisms pubsub`, `python manage.py mechanisms stream`

## Các cơ chế so sánh (theo câu trả lời của thầy trên diễn đàn, 12/11/2026)

Thầy liệt kê các luồng xử lý khi một thao tác giao tiếp bị tạm dừng (non-blocking). Đây là danh sách cơ chế được mô phỏng và so sánh. Thầy cũng nhấn mạnh: hệ điều hành chỉ cho phép tạm dừng I/O, còn **tính đúng và nhất quán là trách nhiệm của tầng ứng dụng**.

| Cơ chế thầy nêu | Trạng thái | Nơi làm / gợi ý mô hình |
|---|---|---|
| **Multi-thread**: mỗi luồng xử lý mới chạy trên một thread | có | `models/runtimes/kernel_thread.py` (pool c thread hoặc mỗi request một thread, thread bị giữ trong lúc chờ I/O) |
| **Event-driven, callback**: đăng ký callback, event loop gọi khi I/O xong | có | `mechanisms.py callback`: callback chạy ngay trong `on_message`, không có `await` |
| **Futures / promises**: placeholder cho kết quả sẽ có | có | `fanout.py`, `mech="future"` |
| **Event loop pub/sub**: một vòng lặp nghe socket, `send()`/`recv()`, phân phát cho handler | có | `mechanisms.py pubsub`: một LP "loop" nhận mọi tin, tra bảng `topic -> handler` |
| **Coroutine asyncio**: `async`/`await`, event loop tạm dừng và tiếp tục coroutine | có | `fanout.py`: `gather`, `as_completed`, `taskgroup` |
| `StreamReader` / `StreamWriter` | có | `mechanisms.py stream`: buffer có giới hạn, backpressure khi đầy (giống `drain()`), reader đọc theo thứ tự |
| `asyncio.run()` / `asyncio.Runner` / custom event loop | có | `sim/launch.py`, `loadgen.py --launcher`; test kết quả giống hệt giữa ba cách |
