# Truy vết yêu cầu đề → code → người phụ trách

Nguồn yêu cầu duy nhất là file `hk261_BKsyspeEvsim.pdf` và thông báo của thầy. Cột "Trạng thái" phản ánh đúng những gì đã có trong repo lúc khởi tạo.

| Yêu cầu (mục đề) | Nơi hiện thực | Người | Trạng thái |
|---|---|---|---|
| 10 bước đánh giá hiệu năng (mục 1) | `report/README.md` | cả nhóm | chưa viết |
| Ánh xạ tham số bài toán sang tham số hàng đợi (mục 1) | `models/README.md` | TV2 | chưa làm |
| M/M/1, M/M/1/K, M/M/∞, M/M/n/n, M/M/c, M/M/c/K (2.1) | `models/queues/` | TV2 | có code + test validation |
| Mạng hàng đợi (2.2) | `models/network/jackson.py` | TV2 | có mạng 2 trạm có phản hồi; cần mở rộng |
| Thiết kế tham chiếu: arrival, server, processing event (2.3) | `models/queues/station.py` | TV2 | có |
| DES trên bkitevsim: Event, LP, Simulation, Dispatcher, LadderQueue (3) | dùng code thầy + `common/bk.py` | TV1 | có; xem `sim/BUGS.md` |
| Giao tiếp non-blocking, buffer giữ thứ tự (4) | `sim/nbloop.py`, `scenarios/channel.py` | TV1, TV3 | có |
| `gather`, `TaskGroup`, `as_completed`, `Future` (4) | `scenarios/fanout.py` | TV3 | có |
| `asyncio.Runner`, custom event loop (4) | – | TV3 | **chưa làm** |
| Event queue, async task scheduler, completion notification (5.1) | `sim/nbloop.py` | TV1 | có |
| Synchronization và causality (5.1) | `sim/nbloop.py` (`CausalityError`), `station.py` | TV1 | có kiểm tra cơ bản |
| Vòng đời tác vụ: tạo, xong, huỷ, timeout, lỗi giao tiếp (5.1) | `sim/nbloop.py`, `scenarios/fanout.py` | TV1, TV3 | có; lỗi giao tiếp mới ở mức kịch bản |
| Tách thời gian mô phỏng khỏi thời gian thật (5.1) | timeout bằng event `__TIMER__` | TV1 | có test |
| Verification vs validation (5.1) | `tests/` | TV1, TV2 | có bộ test khởi đầu |
| Chạy GIL và không GIL (thông báo của thầy) | `experiments/gil_compare.py` | TV3 | có script |
| Java Loom (nếu có điều kiện) | – | TV3 | tuỳ chọn |
| Đối chiếu so sánh bên ngoài (thông báo của thầy) | `analysis/README.md` | TV4 | chưa làm |
| Nộp Phase 1, 2; chấm chéo Phase 3 (6, 7) | `report/README.md` | TV4 | khung |
