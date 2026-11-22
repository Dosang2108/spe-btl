# TV1 – Bộ mô phỏng, lớp bất đồng bộ và kiểm chứng công cụ DES

**Mục đề phụ trách:** 2.1 (6 mô hình, ở `models/queues/`), 3 (DES), 4 (non-blocking), 5.1 (yêu cầu bất đồng bộ); bước 6 (chọn kỹ thuật); verification (`tests/`).
**Review chéo:** TV4 duyệt phần của TV1; TV1 duyệt phần của TV2.

## Đã có sẵn trong folder

| File | Nội dung |
|---|---|
| `nbloop.py` | `NBEventLoop` (kế thừa `BkSysCoEventLoop`), `NBProcess` (LP non-blocking), `SimResource` (tài nguyên FIFO, `acquire(timeout=)` theo thời gian mô phỏng), `SimTimeout` |
| `launch.py` | Ba cách khởi chạy một `NBEventLoop`: `asyncio.run`, `asyncio.Runner`, custom event loop (`asyncio.new_event_loop`); cùng seed cho kết quả giống hệt |
| `BUGS.md` | Sổ 11 lỗi của bkitevsim gốc, có vị trí và test tái hiện |
| `patches/` | Chỗ đặt bản vá nếu cần (hiện chưa cần) |
| `../tests/test_nbloop.py` | 9 test cho lớp non-blocking |
| `../tests/test_bkitevsim_bugs.py` | Bằng chứng cho các lỗi B1, B2, B3, B5, B6, B11 |
| `../models/runtimes/message_queue.py` | Hàng đợi tin nhắn sức chứa K dựng trên hộp thư của `NBProcess` (ca kiểm chứng M/M/c/K) |

Ghi chú hiệu năng: `NBProcess` theo dõi tác vụ con bằng done-callback thay vì quét cả danh sách mỗi bước, nên mô phỏng có hàng nghìn request đang chờ (server quá tải) không còn chậm theo bình phương số tác vụ.

API của `NBProcess` (cả nhóm dùng):

```python
self.now                                  # thời gian mô phỏng
self.send(to, "TYPE", payload, delay=0)   # gửi KHÔNG chờ
ev = await self.recv("TYPE", timeout=T)   # chờ tin, timeout theo thời gian mô phỏng -> SimTimeout
await self.sleep(dt)                      # tiêu tốn dt thời gian mô phỏng
self.spawn(coro)                          # tác vụ con, lỗi được nổi lên
def on_message(self, ev) -> bool          # xử lý ngay lúc tin đến (vd: kiểm tra sức chứa)
```

## Việc cần làm

- [ ] Cả nhóm chạy `python manage.py samples`. TV1 đọc trace ở mức DEBUG và vẽ lại Hình 4 (event simulation) và Hình 5 (event loop) của đề từ trace thật.
    - DoD: một trang giải thích 3 dispatcher (Sequential, Distributed, BkSysCoEventLoop) đều chạy tuần tự một luồng.
    - DoD: giải thích vì sao `distributed_sequential_app` thực tế chạy `BkSysCoEventLoop` (`Simulation._create_dispatcher` tự đổi khi thấy LP coroutine).
- [ ] Đọc kỹ `nbloop.py`, chạy `python manage.py verify`. Trình bày cho nhóm cách `_drain()` phát hiện tĩnh lặng và cách timeout chạy bằng event `__TIMER__`.
- [ ] Rà lại `BUGS.md`: tự tái hiện từng lỗi, bổ sung lỗi mới nếu thấy, và hỏi thầy những điểm chưa chắc (B2, B4) trên diễn đàn. B1 thầy đã trả lời là được sửa (xem `BUGS.md`).
- [ ] Bổ sung phần còn thiếu của mục 5.1: **lỗi giao tiếp** ở mức lớp nền, ví dụ `send(..., loss_prob=p)` dùng luồng ngẫu nhiên riêng. Hiện mới làm ở mức kịch bản (`p_loss` trong `fanout.py`).
- [ ] Thêm các test verification còn thiếu theo slide PE7:
    - [ ] trace mức event cho một ca nhỏ, so tay với kết quả mong đợi;
    - [ ] continuity test: tăng nhẹ λ thì metric thay đổi nhẹ;
    - [ ] degeneracy test: λ rất nhỏ, K = 1, c = 1;
    - [ ] seed independence: nhiều seed cho kết quả nằm trong KTC của nhau.
- [ ] Viết phần **Kiến trúc và sơ đồ lớp** cho báo cáo Phase 2: quan hệ giữa `NBEventLoop`, `NBProcess`, `BkSysCoEventLoop`, `LadderQueue`, `Event`.
- [ ] Bước 6: viết lý do chọn mô phỏng làm kỹ thuật chính và giải tích làm kỹ thuật hỗ trợ (slide PE3: "until validated, all evaluation results are suspect").

## Định nghĩa hoàn thành

`python manage.py test` đạt hết. Mỗi lỗi trong `BUGS.md` có test hoặc mô tả tái hiện được. Không có chỗ nào dùng thời gian thật để điều khiển thời gian mô phỏng.
