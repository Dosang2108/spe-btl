# experiments – Ma trận thí nghiệm

Mỗi thí nghiệm là một file JSON trong `configs/`. Chạy bằng:

```
python manage.py matrix experiments/configs/<tên>.json
```

Kết quả được ghi vào `results/raw/<name>__<thời gian>__<python>.csv` (mỗi dòng là một lần chạy) và `results/raw/<cùng tên>.meta.json` (commit, có thay đổi chưa commit không, cấu hình đầy đủ, phiên bản Python, GIL, CPU).

| File | Mục đích | Factor |
|---|---|---|
| `tn1.json` | **Design 2 factor, TN1**: ANOVA hai factor có lặp; EL = node, KT = py_nogil pool 8 thread (giữ thread lúc I/O, CPU FIFO), VT = loom; c ~ Exp(1 ms), w ~ Exp(10 ms) trạm trễ vô hạn, err_p = 0.01, K = 1000 cả 3, sim_t 60 000 ms, warm-up 14 000 ms | runtime (3) × λ ∈ {0.15, 0.58} × 10 lần lặp (60 lần chạy) |
| `tn2.json` | **Design 2 factor, TN2**: đường cong theo tải, capacity | runtime (3) × λ (10 mức, 0.4 tới 4.8) × 10 lần lặp (300 lần chạy) |
| `tn2_pilot.json` | Chạy thử TN2 3 lần lặp, ghi chuỗi t_s để chọn warm-up (`python manage.py warmup`) | như tn2, 3 lần lặp |
| `runtime_compare_v2.json` | **Ma trận chính**: so sánh 5 hệ thống chính và 3 mốc trên cùng workload, cùng bộ seed, có chia thời gian kernel thread (py_gil 5 ms, py_nogil và spring 2.25 ms), lộ trần thread và head-of-line blocking | runtime × λ (6 mức) × io_mean × cpu_cv2 (960 lần chạy) |
| `spring_threads.json` | Quét trần thread Tomcat của spring | spring × threads × io_mean × λ (90 lần chạy) |
| `loom_pinning.json` | Quét pinning của loom | loom × p_pin × jdk × io_mean × λ (120 lần chạy) |
| `py_thread_cost.json` | Quét chi phí tạo thread của py_* (mức quét, không có số đo) | py_* × spawn_cost × λ (120 lần chạy) |
| `queue_validation.json` | Lưu bằng chứng validation 6 mô hình | model |
| `channel_mode_x_load.json` | Blocking vs non-blocking theo tải | mode × λ |
| `fanout_mechanisms.json` | So sánh cơ chế asyncio có lỗi giao tiếp | mech × p_loss |
| `gil_smoke.json` | So sánh nhanh GIL / không GIL | mech |

Chạy song song: `python manage.py matrix experiments/configs/tn2.json --jobs 12` (kết quả giống hệt chạy tuần tự, chỉ `run_wall_s` khác). Cấu hình có `series_bin` thì runner ghi thêm `<csv>__series.csv` (t_s theo khoảng thời điểm đến) cho `analysis/warmup.py`.

Quy tắc:
- **Factor tham số runtime:** runner gộp `fixed` và factor rồi truyền cho MỌI runtime trong file, nên factor như `threads`, `p_pin`, `spawn_cost` gây `TypeError` với runtime không có tham số đó. Quét tham số riêng một runtime bằng file cấu hình chỉ chứa runtime đó (như ba file nhỏ ở trên); factor workload (`lam`, `io_mean`, `cpu_cv2`) dùng chung được.
- **CRN:** mọi tổ hợp factor dùng chung bộ seed `seed0 .. seed0 + replications − 1`, nên có thể so sánh từng cặp.
- **Ghi lại cấu hình:** không sửa file cấu hình sau khi đã chạy thí nghiệm chính. Cần thay đổi thì tạo file mới với `name` mới.
- **Python 3.10:** xoá `taskgroup` khỏi `fanout_mechanisms.json`, vì `TaskGroup` cần Python ≥ 3.11.
