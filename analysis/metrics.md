# Định nghĩa metric

Khung chọn metric theo slide PE3:
- **Phục vụ đúng:** thời gian (responsiveness), tốc độ (productivity), tài nguyên (utilization).
- **Phục vụ sai:** tỉ lệ lỗi.
- **Không phục vụ được:** tỉ lệ bị từ chối hoặc mất.

Cách lấy mẫu chung:
- Metric "theo thời gian" là trung bình có trọng số thời gian (`common/stats.TimeWeighted`).
- Metric "theo mẫu" là trung bình trên các job (`common/stats.Tally`).
- Chỉ tính job **đến sau** thời điểm warm-up.
- Mỗi lần lặp cho ra một giá trị. KTC 95% được tính qua các lần lặp bằng phân phối t (`common/stats.mean_ci`).

## Mô hình hàng đợi (`models/queues/station.py`)

| Metric | Công thức | Đơn vị | Loại |
|---|---|---|---|
| L, Lq | (1/T) ∫ N(t) dt, (1/T) ∫ Nq(t) dt | job | theo thời gian |
| W, Wq | trung bình (t_rời − t_đến), (t_bắt_đầu − t_đến) của job được nhận | đơn vị thời gian | theo mẫu |
| busy, U | (1/T) ∫ số server bận dt; U = busy / c | server; tỉ lệ | theo thời gian |
| P_block | số job bị từ chối / số job đến | tỉ lệ | đếm |
| P_wait | số job phải chờ / số job đến | tỉ lệ | đếm |
| X | số job hoàn tất / (horizon − warmup) | job / đơn vị thời gian | tốc độ |

## Kênh blocking / non-blocking (`scenarios/channel.py`)

| Metric | Ý nghĩa |
|---|---|
| X | số tin được xử lý thành công / thời gian |
| latency_mean, latency_p95 | thời gian từ lúc job đến Sender tới lúc Sender nhận REPLY "ok"; p95 theo nearest-rank |
| P_drop | số tin bị Receiver bỏ / số tin có kết quả |
| sender_holding | tỉ lệ thời gian Sender **bị giữ**: chuẩn bị, cộng chờ REPLY nếu blocking |
| sender_working | tỉ lệ thời gian Sender **thực sự làm việc** (chuẩn bị) |
| sender_L, receiver_L | số job chờ ở Sender; số tin trong Receiver (theo thời gian) |
| receiver_util | tỉ lệ thời gian Receiver bận |

`sender_holding − sender_working` là phần thời gian bị giữ chỉ để chờ. Đây là chi phí mà non-blocking loại bỏ.

## Fan-out (`scenarios/fanout.py`)

| Metric | Ý nghĩa |
|---|---|
| X | số yêu cầu gốc thành công / thời gian |
| latency_mean, latency_p95 | từ lúc yêu cầu gốc đến tới lúc xử lý xong kết quả cuối cùng |
| first_mean | thời gian tới khi có kết quả con đầu tiên |
| P_fail | tỉ lệ yêu cầu gốc thất bại (timeout hoặc mất phản hồi) |
| wasted_frac | phần thời gian server phục vụ yêu cầu con sau khi yêu cầu gốc đã thất bại hoặc bị bỏ |
| cpu_util, server_util | mức bận CPU client; mức bận trung bình của server |

## Client open-loop + mô hình runtime (`scenarios/loadgen.py`, `models/runtimes/`)

Đơn vị thời gian ms. Chỉ tính request gốc đến sau warm-up; `span = horizon − warmup`.

| Metric | Công thức / ý nghĩa | Đơn vị | Khung PE3 |
|---|---|---|---|
| X (goodput) | số request ok / span | request/ms | tốc độ, phục vụ đúng |
| X_all | số request đã có kết quả (ok, timeout, reject, error) / span | request/ms | tốc độ |
| latency_mean, latency_p95, latency_p99 | thời gian từ lúc request đến tới lúc mọi lời gọi con trả ok; p95, p99 theo nearest-rank; chỉ tính request ok | ms | thời gian |
| ts_mean, ts_p99, ts_std, ts_n | t_s theo design 2 factor: thời gian từ lúc request đến tới lúc server trả phản hồi, cho MỌI phản hồi không phải reject (ok, error, và cả phản hồi đến muộn sau timeout); bỏ reject và request chưa xong lúc dừng; chỉ request đến sau warm-up | ms | thời gian |
| P_timeout | số request hết giờ ở client (theo thời gian mô phỏng) / số request đến | tỉ lệ | không phục vụ được |
| P_reject | số request bị server từ chối vì đủ K / số request đến | tỉ lệ | không phục vụ được |
| P_error | số request lỗi (vd hết `db_timeout` khi chờ kết nối Hikari) / số request đến | tỉ lệ | phục vụ sai |
| arrivals, ok, timeouts, rejects, errors, in_flight | số đếm; kiểm tra bảo toàn: arrivals = ok + timeouts + rejects + errors + in_flight | request | verification |
| late_responses | response đến sau khi client đã bỏ (timeout hoặc huỷ): server làm việc vô ích | request | tài nguyên |
| cancelled_calls | lời gọi con bị TaskGroup huỷ vì một lời gọi anh em lỗi | lời gọi | vòng đời tác vụ |
| L_server | (1/T) ∫ số request trong server dt | request | theo thời gian |
| u_cpu | mức bận trung bình của trạm CPU: core (spring), carrier (loom), event loop (node, bun, trung bình các worker với cluster), consumer (mq) | tỉ lệ | tài nguyên |
| busy_cpu, u_core | busy_cpu = số server CPU bận trung bình (tổng thời gian bận / thời gian đo); u_core = busy_cpu / machine_cores (4): mức bận trên 4 core cho mọi cơ chế, nên node (1 event loop) không vượt 0.25 | tỉ lệ | tài nguyên |
| u_threads, Lq_threads | mức bận và độ dài hàng chờ thread Tomcat (spring) | tỉ lệ; request | tài nguyên |
| u_db, Lq_db, db_timeouts | mức bận, hàng chờ pool Hikari; số lần hết giờ chờ kết nối (spring, loom) | tỉ lệ; request; lần | tài nguyên |
| u_pool, Lq_pool | mức bận, hàng chờ libuv thread pool (node, node_cluster, bun) | tỉ lệ; request | tài nguyên |
| pinned | số request bị ghim carrier (loom) | request | – |

Tên metric `u_*` và `Lq_*` chỉ xuất hiện ở runtime có trạm tương ứng; ô trống trong CSV nghĩa là runtime đó không có trạm này.

## Hiệu năng của chính bộ mô phỏng (dùng cho so sánh GIL / không GIL)

| Metric | Ý nghĩa |
|---|---|
| run_wall_s | thời gian chạy thật của một lần lặp (giây) |
| events | số event đã xử lý; events / run_wall_s là tốc độ của bộ mô phỏng |

Hai metric này **không** phải metric của hệ thống được mô phỏng. Chúng không được lẫn vào phần kết luận về cơ chế bất đồng bộ.
