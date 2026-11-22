# bench – Phần A: chạy và đo hệ thống thật

**Người phụ trách:** TV3 (Python asyncio, Node.js, Bun), TV2 (Python 3.13t, Spring Loom, Spring tắt virtual thread); TV4 chốt quy trình đo và schema CSV.
**Review chéo:** như bảng vai trò của kế hoạch.

Phần A tách biệt với phần B (mô phỏng DES trong `sim/`, `models/`, `scenarios/`). Ở đây là **hệ thống thật**, chạy bằng thời gian thật; quy tắc "không dùng thời gian thật" của phần B không áp dụng cho folder này. Số đo phần A dùng vào hai việc:
1. **Hiệu chỉnh:** đo thời gian phục vụ ở tải thấp của từng hệ thống để điền `cpu_scale`, `io_scale` cho mô hình DES.
2. **Validation:** so kết quả mô phỏng với số đo thật ở cùng λ (độ trễ trung bình, p95, throughput, utilization CPU).

Trạng thái: **chưa có code**, mới có quy trình dưới đây.

## Dịch vụ mẫu (giống hệt trên mọi hệ thống)

`GET /work?cpu_ms=<x>&io_ms=<y>`:
1. chạy CPU bận đúng `x` ms (vòng lặp tính toán, đo bằng đồng hồ monotonic của hệ thống đó);
2. chờ I/O không chặn `y` ms (giả lập gọi DB hoặc dịch vụ khác);
3. trả `200` với một chuỗi ngắn.

Client chọn `x`, `y` theo cùng phân phối với workload DES (`cpu ~ Exp(cpu_mean)`, `io ~ Exp(io_mean)`), cùng seed, để hai phần nhận cùng chuỗi nhu cầu.

| Hệ thống | Cách tiếp cận | Cách hiện thực dịch vụ | Ứng với mô hình DES |
|---|---|---|---|
| Python asyncio | event loop | `asyncio.start_server` (StreamReader / StreamWriter), I/O bằng `asyncio.sleep` | `asyncio` |
| Node.js | event loop | module `http`, I/O bằng `setTimeout` | `node` (và `node_cluster` với module `cluster`) |
| Bun | multi kernel thread | `Bun.serve` chạy trong N Worker (mỗi Worker một kernel thread có event loop riêng) | `bun` (`threads` = N) |
| Python 3.13t | multi kernel thread | `http.server.ThreadingHTTPServer` (mỗi request một thread), I/O bằng `time.sleep` (chặn thread, nhả GIL); chạy bản có GIL để làm mốc; thêm biến thể `ThreadPoolExecutor` 8 thread nếu còn thời gian | `py_nogil`, `py_gil` (`threads=None`; biến thể pool: `threads=8`) |
| Spring Loom | multi virtual thread | Spring Boot, `spring.threads.virtual.enabled=true`, I/O bằng `Thread.sleep` | `loom` (tắt virtual thread: `spring`) |

## Quy trình đo

- Máy chạy server và máy (hoặc các core) chạy bộ sinh tải tách riêng; ghi số core dành cho server, khớp với `cores` của mô hình.
- Sinh tải **open-loop** tốc độ cố định (wrk2, hoặc client asyncio tự viết hẹn giờ theo lịch Poisson) để tránh coordinated omission.
- Mỗi mức λ: warm-up rồi đo trong khoảng cố định; lặp ít nhất 5 lần; báo trung bình và KTC 95%.
- Metric giống phần B (`analysis/metrics.md`): goodput, tỉ lệ lỗi / timeout, độ trễ mean / p95 / p99, utilization CPU.
- Mỗi lần chạy ghi: phiên bản runtime (Python, Node.js, Bun, JDK), cấu hình (số Worker, số thread, cờ GIL), thông tin máy, commit hash. Ghi log thô vào `results/raw/bench__*.csv`, không sửa tay.

## Việc cần làm

- [ ] TV4: chốt schema CSV và mức λ chung cho phần A và phần B.
- [ ] TV3: dịch vụ mẫu cho Python asyncio, Node.js, Bun; script chạy.
- [ ] TV2: dịch vụ mẫu cho Python 3.13t (và bản có GIL), Spring Loom (và tắt virtual thread).
- [ ] TV2, TV3: đo ở tải thấp để lấy thời gian phục vụ, điền `cpu_scale`, `io_scale` vào `experiments/configs/`.
- [ ] TV4: bảng và hình đối chiếu mô phỏng với số đo thật.
