# TV2 – Mô hình hàng đợi và giải tích

**Mục đề phụ trách:** 2.1 (6 mô hình), 2.2 (mạng hàng đợi), 2.3 (thiết kế tham chiếu); bước 1, 2, 4, 5; validation.
**Review chéo:** TV1.

## Đã có sẵn trong folder

| File | Nội dung |
|---|---|
| `queues/analytic.py` | Công thức chính xác cho cả 6 mô hình qua một hàm `mmck(lam, mu, c, K)`, thêm Pollaczek–Khinchine cho M/G/1 |
| `queues/station.py` | `SourceLP` (arrival event), `StationLP` (server M/M/c/K tổng quát), `SinkLP`, chạy trên `SequentialEventDispatcher` của thầy |
| `queues/run_queue.py` | So mô phỏng với giải tích, in bảng kèm KTC 95% |
| `network/jackson.py` | Mạng Jackson 2 trạm có vòng phản hồi, kèm lời giải giải tích |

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

- [ ] Bước 1–2 cho bài nộp Phase 1: mục tiêu, ranh giới hệ thống, dịch vụ và các kết quả (đúng / sai / không phục vụ được) của hệ thống giao tiếp bất đồng bộ nhóm chọn.
- [ ] **Ánh xạ tham số** bài toán thật sang tham số hàng đợi (λ, µ, c, K, xác suất định tuyến), theo mục 1 của đề. Bảng ánh xạ phải dùng được cho cả hai kịch bản trong `scenarios/`.
- [ ] Đọc hiểu `analytic.py` và tự kiểm lại công thức với slide PE4. Ghi nguồn công thức vào báo cáo.
- [ ] Chạy validation đầy đủ (horizon ≥ 20000, `--reps 10`) cho cả 6 mô hình ở ít nhất 2 mức tải (ρ ≈ 0,5 và ρ ≈ 0,9). Lưu bằng `python manage.py matrix experiments/configs/queue_validation.json`.
    - DoD: mọi metric nằm trong KTC 95% hoặc lệch dưới 2%.
- [ ] Mở rộng mạng hàng đợi theo Hình 1 của đề, ví dụ thêm nhánh song song. Cập nhật `traffic()` và test tương ứng.
- [ ] Xác định **giai đoạn transient** (slide PE7) thay vì cố định `warmup`: vẽ trung bình chạy của L theo thời gian và chọn điểm cắt.
- [ ] Bước 4–5: bảng tham số hệ thống và workload (đơn vị, miền giá trị, lý do chọn); chọn factor và mức cho thí nghiệm, phối hợp với TV4.

## Định nghĩa hoàn thành

Bảng so sánh giải tích và mô phỏng cho 6 mô hình và mạng nằm trong báo cáo. Mỗi con số trong bảng có file CSV trong `results/raw/` làm nguồn.
