# models – Mô hình hàng đợi, mạng hàng đợi và mô hình runtime

Phân công theo kế hoạch:

| Folder | Người | Mục đề | Review chéo |
|---|---|---|---|
| `queues/` | TV1 | 2.1 (6 mô hình một hàng đợi), validation với giải tích | TV4 |
| `network/` | TV2 | 2.2–2.3 (mạng hàng đợi, thiết kế tham chiếu); bước 1, 2 | TV1 |
| `runtimes/` | TV2 (Spring, Loom), TV3 (Node.js, cluster, Bun), TV1 (data based) | 2.2, 4; bước 4, 5 | TV1 cho TV2, TV2 cho TV3, TV4 cho TV1 |

Sáu mô hình một hàng đợi là bước kiểm chứng bộ mô phỏng trước khi mô hình 3 runtime. Mô hình của 3 runtime chính là các mạng hàng đợi, dựng lại từ các trạm đã kiểm chứng: `SimResource` (trạm FIFO c server) và trạm trễ M/M/∞. Chi tiết: `runtimes/README.md`.

## Đã có sẵn trong folder

| File | Nội dung |
|---|---|
| `queues/analytic.py` | Công thức chính xác cho cả 6 mô hình qua một hàm `mmck(lam, mu, c, K)`, thêm Pollaczek–Khinchine cho M/G/1 |
| `queues/station.py` | `SourceLP` (arrival event), `StationLP` (server M/M/c/K tổng quát), `SinkLP`, chạy trên `SequentialEventDispatcher` của thầy |
| `queues/run_queue.py` | So mô phỏng với giải tích, in bảng kèm KTC 95% |
| `network/jackson.py` | Mạng Jackson 2 trạm có vòng phản hồi, kèm lời giải giải tích |
| `runtimes/thread_based.py` | Spring tắt virtual thread (Tomcat threads + Hikari), Spring + Loom (carrier, pinning, JDK) |
| `runtimes/function_based.py` | Node.js 1 process, Node.js cluster, Bun (event loop + libuv thread pool) |
| `runtimes/data_based.py` | Hàng đợi tin nhắn có sức chứa K, c consumer |
| `runtimes/registry.py` | Tên runtime -> lớp + tham số mặc định (`spring`, `loom`, `node`, `node_cluster`, `bun`, `mq`) |

Ánh xạ 6 mô hình sang `(c, K)`:

| Mô hình | c | K | Lệnh mẫu |
|---|---|---|---|
| M/M/1 | 1 | ∞ | `python manage.py queue --model mm1 --lam 0.8 --mu 1` |
| M/M/1/K | 1 | K | `python manage.py queue --model mm1k --lam 0.9 --mu 1 --K 5` |
| M/M/∞ | ∞ | ∞ | `python manage.py queue --model mminf --lam 3 --mu 1` |
| M/M/n/n | n | n | `python manage.py queue --model mmnn --lam 3 --mu 1 --c 4` |
| M/M/c | c | ∞ | `python manage.py queue --model mmc --lam 3 --mu 1 --c 4` |
| M/M/c/K | c | K | `python manage.py queue --model mmck --lam 3 --mu 1 --c 4 --K 8` |

Mạng: `python manage.py network --lam 1.2 --q 0.2`

## Việc cần làm

- [ ] TV2, bước 1–2 cho bài nộp Phase 1: mục tiêu, ranh giới hệ thống (client, server, DB), dịch vụ và các kết quả (thành công, lỗi, timeout, bị từ chối) của server Node.js, Bun, Spring, Spring Loom.
- [ ] TV2, TV3: **ánh xạ tham số** bài toán thật sang tham số hàng đợi (λ, µ, c, K, xác suất định tuyến), theo mục 1 của đề. Bản đầu nằm trong `runtimes/README.md`; cần đưa vào báo cáo Phase 1.
- [ ] Đọc hiểu `analytic.py` và tự kiểm lại công thức với slide PE4. Ghi nguồn công thức vào báo cáo.
- [ ] Chạy validation đầy đủ (horizon ≥ 20000, `--reps 10`) cho cả 6 mô hình ở ít nhất 2 mức tải (ρ ≈ 0,5 và ρ ≈ 0,9). Lưu bằng `python manage.py matrix experiments/configs/queue_validation.json`.
    - DoD: mọi metric nằm trong KTC 95% hoặc lệch dưới 2%.
- [ ] Mở rộng mạng hàng đợi theo Hình 1 của đề, ví dụ thêm nhánh song song. Cập nhật `traffic()` và test tương ứng.
- [ ] Xác định **giai đoạn transient** (slide PE7) thay vì cố định `warmup`: vẽ trung bình chạy của L theo thời gian và chọn điểm cắt.
- [ ] Bước 4–5: bảng tham số hệ thống và workload (đơn vị, miền giá trị, lý do chọn); chọn factor và mức cho thí nghiệm, phối hợp với TV4.

## Định nghĩa hoàn thành

Bảng so sánh giải tích và mô phỏng cho 6 mô hình và mạng nằm trong báo cáo. Mỗi con số trong bảng có file CSV trong `results/raw/` làm nguồn.
