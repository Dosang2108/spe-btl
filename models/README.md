# models – Mô hình hàng đợi, mạng hàng đợi và mô hình DES của các hệ thống bất đồng bộ

Sáu mô hình một hàng đợi (mục 2.1) là bước kiểm chứng công cụ DES trước khi mô hình các hệ thống. Mô hình của các hệ thống (event loop, multi kernel thread, multi virtual thread) là các mạng hàng đợi, dựng lại từ các trạm đã kiểm chứng: `SimResource` (trạm FIFO c server) và trạm trễ M/M/∞. Chi tiết: `runtimes/README.md`.

## Nội dung

| File | Nội dung |
|---|---|
| `queues/analytic.py` | Công thức chính xác cho cả 6 mô hình qua một hàm `mmck(lam, mu, c, K)`, thêm Pollaczek–Khinchine cho M/G/1 |
| `queues/station.py` | `SourceLP` (arrival event), `StationLP` (server M/M/c/K tổng quát), `SinkLP`, chạy trên `SequentialEventDispatcher` của thầy |
| `queues/run_queue.py` | So mô phỏng với giải tích, in bảng kèm KTC 95% |
| `network/jackson.py` | Mạng Jackson 2 trạm có vòng phản hồi, kèm lời giải giải tích |
| `runtimes/event_loop.py` | Event loop: Python asyncio, Node.js 1 process, Node.js cluster (event loop + thread pool phụ) |
| `runtimes/kernel_thread.py` | Multi kernel thread: Bun (nhiều Worker), Python bỏ GIL / có GIL, Spring tắt virtual thread (Tomcat threads + Hikari) |
| `runtimes/virtual_thread.py` | Multi virtual thread: Spring + Loom (carrier, pinning, JDK) |
| `runtimes/message_queue.py` | Hàng đợi tin nhắn có sức chứa K, c consumer (ca kiểm chứng, ngoài ba nhóm) |
| `runtimes/registry.py` | Tên runtime -> lớp + tham số mặc định và nhóm (`asyncio`, `node`, `node_cluster`, `bun`, `py_nogil`, `py_gil`, `spring`, `loom`, `mq`) |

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
