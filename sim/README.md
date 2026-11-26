# sim – Bộ mô phỏng và lớp bất đồng bộ

## Nội dung

| File | Nội dung |
|---|---|
| `nbloop.py` | `NBEventLoop` (kế thừa `BkSysCoEventLoop`), `NBProcess` (LP non-blocking), `SimResource` (tài nguyên FIFO, `acquire(timeout=)` theo thời gian mô phỏng), `SimTimeout` |
| `launch.py` | Ba cách khởi chạy một `NBEventLoop`: `asyncio.run`, `asyncio.Runner`, custom event loop (`asyncio.new_event_loop`); cùng seed cho kết quả giống hệt |
| `BUGS.md` | Sổ 11 lỗi của bkitevsim gốc, có vị trí và test tái hiện |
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
