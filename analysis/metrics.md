# Định nghĩa metric (bản nháp, TV4 hoàn thiện cho Phase 1)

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

## Hiệu năng của chính bộ mô phỏng (dùng cho so sánh GIL / không GIL)

| Metric | Ý nghĩa |
|---|---|
| run_wall_s | thời gian chạy thật của một lần lặp (giây) |
| events | số event đã xử lý; events / run_wall_s là tốc độ của bộ mô phỏng |

Hai metric này **không** phải metric của hệ thống được mô phỏng. Chúng không được lẫn vào phần kết luận về cơ chế bất đồng bộ.
