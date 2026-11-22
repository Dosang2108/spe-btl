# Lộ trình đọc repo (phần mô phỏng)

Danh sách file cần đọc, theo thứ tự, để: hiểu cấu trúc repo, hiểu vai trò các file mã nguồn, tự chạy mô phỏng, hiểu và cấu hình tham số, đọc hiểu log, so sánh và đối chiếu mô phỏng của ba cách tiếp cận (event loop, multi kernel thread, multi virtual thread). Chưa gồm phần đo hệ thống thật (`bench/`).

## Bước 1. Hiểu cấu trúc repo

| File | Đọc để |
|---|---|
| `README.md` | tổng quan đề bài, cách cài, bảng lệnh chính, trạng thái |
| `docs/03-huong-dan-doc-code.md` | **file trung tâm**: bản đồ thư mục (mục 3), luồng một request (mục 5), metric, bài tập |
| `docs/04-danh-sach-van-de.md` | những gì đã sửa, chưa sửa, hạn chế của mô hình |

## Bước 2. Hiểu vai trò các file mã nguồn (theo thứ tự phụ thuộc)

1. `sim/README.md`, rồi `sim/nbloop.py`: lõi DES của nhóm trên bkitevsim (thời gian mô phỏng, `send`/`recv`, `SimResource`). Đọc kèm `sim/BUGS.md` để biết vì sao cần lớp này.
2. `common/rng.py` (seed, CRN) và `common/stats.py` (trung bình, phân vị, KTC 95%). Hai file ngắn.
3. `scenarios/loadgen.py`: client sinh tải và **nơi tính toàn bộ metric** (hàm `run`).
4. `models/runtimes/base.py`: khung chung của mọi mô hình hệ thống.
5. Ba file mô hình, ứng với ba cách tiếp cận:
   - `models/runtimes/event_loop.py`: Node.js, asyncio
   - `models/runtimes/kernel_thread.py`: Bun, Python, Spring tắt virtual thread
   - `models/runtimes/virtual_thread.py`: Spring Loom
6. `models/runtimes/registry.py`: tên runtime, tham số mặc định, cách tạo mô hình.

Có thể bỏ qua ở lần đọc đầu (phục vụ kiểm chứng công cụ DES hoặc kịch bản phụ): `sim/launch.py`, `common/bk.py`, `common/results.py`, `models/runtimes/message_queue.py`, `scenarios/channel.py`, `scenarios/fanout.py`, `models/queues/*`, `models/network/*`.

## Bước 3. Tự chạy mô phỏng

- `manage.py`: điểm vào duy nhất (`check`, `test`, `runtime`, `matrix`, `summarize`).
- `scenarios/README.md`: các cờ của lệnh `runtime` (`--lam`, `--io-mean`, `--config`, ...).
- Làm bài tập 1 đến 3 trong `docs/03-huong-dan-doc-code.md` mục 11; chạy lại phải ra đúng số ghi trong đó.

## Bước 4. Hiểu và cấu hình tham số

| File | Nội dung |
|---|---|
| `models/runtimes/README.md` | **quan trọng nhất**: sơ đồ hàng đợi từng hệ thống, bảng tham số kèm nguồn, giả định, ca suy biến |
| `experiments/configs/runtime_compare_v2.json` | cấu hình chính: workload, tham số từng runtime, các factor quét; CLI `runtime` mặc định đọc file này |
| `experiments/configs/spring_threads.json`, `loom_pinning.json`, `py_thread_cost.json` | ba ma trận nhỏ: số thread Tomcat, pinning của Loom, chi phí tạo thread |
| `experiments/configs/runtime_compare.json` | bản v1, mốc tham chiếu khi không chia thời gian CPU |
| `experiments/README.md` | cấu trúc file cấu hình (`fixed`, `factors`, `replications`, `seed0`), quy tắc đổi `name` khi sửa |

## Bước 5. Đọc hiểu log

| File | Nội dung |
|---|---|
| `analysis/metrics.md` | định nghĩa chính thức từng cột metric, mục "Client open-loop + mô hình runtime" |
| `docs/03-huong-dan-doc-code.md` mục 8, 9 | cách đọc, các bẫy, kiểm tra bảo toàn và định luật Little |
| `experiments/run_matrix.py` | cách một lần chạy ghi `results/raw/*.csv` và `.meta.json` |
| `results/EXCLUDED.md` | các lần chạy bị loại và lý do |

## Bước 6. So sánh, đối chiếu ba mô hình

- `analysis/README.md` và `analysis/summarize.py`: gom CSV thành bảng trung bình ± KTC 95% theo runtime và λ.
- `docs/03-huong-dan-doc-code.md` mục 6, phần "Hệ quả": cặp mô hình nào gần trùng nhau, khi nào tách ra, vì sao.
- `models/runtimes/README.md`: giải thích vì sao một hệ thống nhanh hay chậm hơn (trạm nào nghẽn, có giữ thread khi chờ I/O không).
- `tests/test_runtimes.py`: mỗi mô hình ở ca suy biến khớp công thức nào; đây là bằng chứng mô hình đúng khi bảo vệ.

Ứng giữa hệ thống và tên mô hình: Node.js là `node`, `node_cluster`; Bun là `bun`; Spring Loom là `loom`; Spring tắt virtual thread là `spring`; Python là `asyncio`, `py_gil`, `py_nogil`.

## Bài luyện cả quy trình

```
python manage.py matrix experiments/configs/spring_threads.json
python manage.py summarize "results/raw/spring_threads__*.csv" --by runtime,lam --metrics X,latency_mean,P_timeout
```

Lệnh `matrix` ghi log vào `results/raw/`; quy tắc nhóm là không sửa, không xoá file trong đó. Nếu chỉ chạy để luyện, ghi lần chạy đó vào `results/EXCLUDED.md`. Lần chạy chính thức phải chạy trên code đã commit.
