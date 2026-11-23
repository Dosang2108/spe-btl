# experiments – Ma trận thí nghiệm (TV4 thiết kế, TV2/TV3 chạy)

Mỗi thí nghiệm là một file JSON trong `configs/`. Chạy bằng:

```
python manage.py matrix experiments/configs/<tên>.json
```

Kết quả được ghi vào `results/raw/<name>__<thời gian>__<python>.csv` (mỗi dòng là một lần chạy) và `results/raw/<cùng tên>.meta.json` (commit, có thay đổi chưa commit không, cấu hình đầy đủ, phiên bản Python, GIL, CPU).

| File | Mục đích | Factor |
|---|---|---|
| `runtime_compare_v2.json` | **Ma trận chính mới**: so sánh có chia thời gian kernel thread (py_gil 5 ms, py_nogil và spring 2.25 ms), lộ trần thread và head-of-line blocking (vấn đề #9) | runtime × λ (6 mức) × io_mean × cpu_cv2 (960 lần chạy) |
| `spring_threads.json` | Quét trần thread Tomcat của spring | spring × threads × io_mean × λ (90 lần chạy) |
| `loom_pinning.json` | Quét pinning của loom | loom × p_pin × jdk × io_mean × λ (120 lần chạy) |
| `py_thread_cost.json` | Quét chi phí tạo thread của py_* (mức quét, không có số đo) | py_* × spawn_cost × λ (120 lần chạy) |
| `runtime_compare.json` | v1, giữ làm tham chiếu không chia thời gian. **So sánh mô hình DES của 5 hệ thống chính** (asyncio, node, bun, py_nogil, loom) và 3 mốc (node_cluster, py_gil, spring) trên cùng workload và cùng bộ seed | runtime × λ |
| `queue_validation.json` | Lưu bằng chứng validation 6 mô hình | model |
| `channel_mode_x_load.json` | Blocking vs non-blocking theo tải | mode × λ |
| `fanout_mechanisms.json` | So sánh cơ chế asyncio có lỗi giao tiếp | mech × p_loss |
| `gil_smoke.json` | So sánh nhanh GIL / không GIL | mech |

Quy tắc:
- **Factor tham số runtime:** runner gộp `fixed` và factor rồi truyền cho MỌI runtime trong file, nên factor như `threads`, `p_pin`, `spawn_cost` gây `TypeError` với runtime không có tham số đó. Quét tham số riêng một runtime bằng file cấu hình chỉ chứa runtime đó (như ba file nhỏ ở trên); factor workload (`lam`, `io_mean`, `cpu_cv2`) dùng chung được.
- **CRN:** mọi tổ hợp factor dùng chung bộ seed `seed0 .. seed0 + replications − 1`, nên có thể so sánh từng cặp.
- **Thứ tự làm việc:** TV4 chốt số lần lặp và mức factor trước khi chạy thí nghiệm chính. Chạy thử vài seed để ước lượng phương sai, từ đó tính số lần lặp cần thiết.
- **Ghi lại cấu hình:** không sửa file cấu hình sau khi đã chạy thí nghiệm chính. Cần thay đổi thì tạo file mới với `name` mới.
- **Python 3.10:** xoá `taskgroup` khỏi `fanout_mechanisms.json`, vì `TaskGroup` cần Python ≥ 3.11.
