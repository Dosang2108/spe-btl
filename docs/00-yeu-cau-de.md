# Truy vết yêu cầu đề → code → người phụ trách

Nguồn yêu cầu là file `hk261_BKsyspeEvsim.pdf`, thông báo của thầy (gồm câu trả lời trên diễn đàn ngày 12/11/2026 về các cơ chế non-blocking) và kế hoạch nhóm đã chốt. Đề hk261 là đề asynchronous: mô phỏng bằng asyncio các mô hình hàng đợi của Node.js, Bun và Java Spring Loom trên bkitevsim, rồi đo đạc, đánh giá và báo cáo. Cột "Trạng thái" phản ánh đúng những gì đang có trong repo.

Người phụ trách theo bảng vai trò của kế hoạch: TV1 bộ mô phỏng và data based; TV2 thread based; TV3 function based và client; TV4 metric, thí nghiệm, báo cáo.

| Yêu cầu (mục đề) | Nơi hiện thực | Người | Trạng thái |
|---|---|---|---|
| 10 bước đánh giá hiệu năng (mục 1) | `report/README.md` | cả nhóm | chưa viết |
| Ánh xạ tham số bài toán sang tham số hàng đợi (mục 1) | `models/runtimes/README.md` (bảng tham số, nguồn) | TV2, TV3 | có bản đầu cho 5 runtime; cần đưa vào báo cáo Phase 1 |
| M/M/1, M/M/1/K, M/M/∞, M/M/n/n, M/M/c, M/M/c/K (2.1) | `models/queues/` | TV1 | có code + test validation |
| Mạng hàng đợi (2.2) | `models/network/jackson.py`; mô hình runtime là mạng hàng đợi | TV2 | có mạng Jackson 2 trạm; các runtime là mạng nhiều trạm |
| Thiết kế tham chiếu: arrival, server, processing event (2.3) | `models/queues/station.py`, `scenarios/loadgen.py` (arrival), `models/runtimes/` (server) | TV2 | có |
| DES trên bkitevsim: Event, LP, Simulation, Dispatcher, LadderQueue (3) | dùng code thầy + `common/bk.py` | TV1 | có; xem `sim/BUGS.md` |
| Giao tiếp non-blocking, buffer giữ thứ tự (4) | `sim/nbloop.py`, `scenarios/channel.py` | TV1, TV3 | có |
| `gather`, `TaskGroup`, `as_completed`, `Future` (4) | `scenarios/fanout.py`, `scenarios/loadgen.py` | TV3 | có |
| `asyncio.Runner`, custom event loop (4; diễn đàn 12/11) | `sim/launch.py`, `scenarios/loadgen.py --launcher` | TV3 | có; test cùng seed cho kết quả giống hệt giữa `asyncio.run`, `Runner`, `new_event_loop` |
| Client open-loop, mỗi request là một tác vụ asyncio, timeout theo thời gian mô phỏng (kế hoạch, TV3) | `scenarios/loadgen.py` | TV3 | có |
| Thread based: Spring tắt virtual thread (M/M/c/K + Hikari) | `models/runtimes/thread_based.py` | TV2 | có + test M/M/c, M/M/c/K |
| Thread based: Spring + Loom, biến thể pinning, JDK là factor | `models/runtimes/thread_based.py` | TV2 | có + test; chưa quét `p_pin` |
| Function based: Node.js 1 process, cluster, Bun (khác biệt là tham số) | `models/runtimes/function_based.py` | TV3 | có + test M/M/1, M/M/4 libuv, N×M/M/1; tham số Bun chưa có số đo |
| Data based: event queue, buffer tin nhắn sức chứa K | `sim/nbloop.py`, `models/runtimes/data_based.py` | TV1 | có + test M/M/1/K |
| So sánh 5 cấu hình runtime trên cùng workload và seed | `experiments/configs/runtime_compare.json`, `results/raw/runtime_compare__*` | TV2, TV3, TV4 | có cấu hình khởi đầu và log thô; TV4 chưa chốt mức factor |
| Multi-thread: mỗi luồng xử lý một thread (diễn đàn 12/11) | mô hình: `SpringPlatformThreads` | TV2 | mô hình hàng đợi có; thí nghiệm thread thật dưới GIL / không GIL **chưa làm** |
| Event-driven với callback (diễn đàn 12/11) | mô hình: `EventLoopRuntime` | TV3 | mô hình hàng đợi có; cơ chế callback thuần ở client **chưa làm** |
| Event loop pub/sub với socket `send()`/`recv()` (diễn đàn 12/11) | – | TV3 | **chưa làm** |
| `StreamReader` / `StreamWriter` (diễn đàn 12/11) | – | TV3 | **chưa làm** |
| Tính đúng và nhất quán là trách nhiệm tầng ứng dụng (diễn đàn 12/11) | `common/bk.py`, `sim/nbloop.py`, `sim/BUGS.md` | TV1 | có; xem phản hồi về B1 |
| Event queue theo timestamp và độ ưu tiên (5.1) | `sim/nbloop.py` | TV1 | theo timestamp có; **độ ưu tiên chưa có** (`Event` của thầy không có trường priority, lỗi B11) |
| Async task scheduler, completion notification (5.1) | `sim/nbloop.py` | TV1 | có |
| Synchronization và causality (5.1) | `sim/nbloop.py` (`CausalityError`), `station.py` | TV1 | có kiểm tra cơ bản |
| Vòng đời tác vụ: tạo, xong, huỷ, timeout, lỗi giao tiếp (5.1) | `sim/nbloop.py`, `scenarios/fanout.py`, `scenarios/loadgen.py` | TV1, TV3 | có; lỗi giao tiếp mới ở mức kịch bản (mất phản hồi, từ chối, hết giờ chờ kết nối DB) |
| Tách thời gian mô phỏng khỏi thời gian thật (5.1) | timeout bằng event `__TIMER__`, kể cả timeout chờ tài nguyên | TV1 | có test |
| Verification vs validation (5.1) | `tests/` (`python manage.py test`) | TV1 | có: 40 test |
| Chạy GIL và không GIL (thông báo của thầy) | `experiments/gil_compare.py` | TV2 | có script cho asyncio; chưa chạy lại với mô hình runtime |
| Bài so sánh bên ngoài: đọc, đăng link, không làm report (thông báo của thầy, kế hoạch) | `docs/02-doc-bai-so-sanh.md` | TV4 | có ghi chú đầu; chưa đăng link |
| Nộp Phase 1 (PDF đặc tả); bài develop (PDF báo cáo + mã nguồn `.zip`); chấm chéo Phase 3 (6, 7) | `report/README.md` | TV4 | khung |
| Đo server Node.js, Bun, Spring thật | – | TV3 | tuỳ chọn, chỉ làm khi phần bắt buộc xong |
