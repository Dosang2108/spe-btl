# Sổ lỗi bkitevsim (bản thầy phát, chưa sửa)

TV1 quản lý file này. Mỗi lỗi có: vị trí, cách tái hiện (test tự động), ảnh hưởng, cách nhóm xử lý.
Nhóm **không sửa thẳng file của thầy** (repo không chứa code bkitevsim, giấy phép chỉ cho dùng để học CO3007). Nhóm xử lý bằng cách kế thừa (`sim/nbloop.py`), chọn tham số an toàn (`common/bk.py`) hoặc vá trong `sim/patches/`. Thầy đã cho phép sửa lỗi (xem phản hồi về B1 bên dưới), nên vá trong `sim/patches/` là hợp lệ khi cần.

**Nguyên tắc của nhóm:** hạn chế tối đa việc sửa code gốc của thầy. Chỉ vá khi **bắt buộc**, tức code gốc làm kết quả mô phỏng sai mà không né được ở tầng của nhóm; mọi vấn đề khác (cơ chế, tham số, mô hình mới, tiện lợi) giải quyết bằng kiến trúc của nhóm: kế thừa trong `sim/`, lớp và mixin trong `models/`, tham số, tầng kịch bản.

Chạy `python manage.py verify` để chạy lại toàn bộ bằng chứng. Các test trong `tests/test_bkitevsim_bugs.py` **khẳng định lỗi còn tồn tại**. Nếu một test thất bại, nghĩa là thầy đã sửa lỗi đó: cập nhật file này.

Câu hỏi còn có thể hỏi thầy nếu nhóm chưa chắc: B2, B4. B1 đã có câu trả lời.

### Phản hồi của thầy về B1 (diễn đàn "Hỏi đáp về nội dung BTL", 12/11/2026)

- **Câu hỏi:** một sinh viên (nhóm khác) hỏi đúng lỗi B1 (`_get_bucket_index` dùng phép chia lấy dư, `pop` không kiểm tra lại timestamp, nên event t = 1030 bị lấy ra trước) và hỏi có được sửa không.
- **Thầy trả lời:** "Được nhé, mình không có nhiều thời gian test nên có thể bỏ sót, em có thể sửa nếu bị lỗi nhé." Tức là **được phép sửa** lỗi của bộ mô phỏng.
- Trong cùng chủ đề, thầy nhắc lại phần cơ chế non-blocking: **trách nhiệm quản lý giao tiếp và bảo đảm nhất quán thuộc về tầng ứng dụng**.
- **Cách nhóm xử lý B1** (đủ để kết quả đúng, không cần vá LadderQueue):
    - chọn `bucket_width` an toàn bằng `bk.safe_bucket_width(horizon)`;
    - kiểm tra nhân quả (`CausalityError`, `_MonotonicLP`) để phát hiện ngay nếu vẫn sai thứ tự;
    - có test chứng minh (`test_B1_*`).
- Nếu sau này cần vá thẳng hành vi của LadderQueue (ví dụ mô phỏng có horizon không biết trước), đặt bản vá trong `sim/patches/` theo quy tắc ở `sim/patches/README.md`, ghi rõ là đã được thầy cho phép.

| Mã | Mức | Vị trí (file:dòng) | Mô tả ngắn | Test |
|---|---|---|---|---|
| B1 | Nặng | `queues/ladder_queue.py:72` | LadderQueue quay vòng, lấy event sai thứ tự | `test_B1_*` |
| B2 | Nặng | `core/logical_coProcess.py:621-637` | `wait_for` bỏ qua tin đã đến trước (mất tín hiệu) | `test_B2_*` |
| B3 | Trung bình | `core/logical_coProcess.py:349, 619` | một event được giao hai lần | `test_B3_*` |
| B4 | Trung bình | `core/logical_coProcess.py:209, 692` | timeout tính bằng giây thật | (gián tiếp qua B5) |
| B5 | Trung bình | `core/logical_coProcess.py:219` | `EVENT_TIMEOUT_ERROR` chưa định nghĩa | `test_B5_*` |
| B6 | Nhẹ | `core/logical_coProcess.py:27` | import `bkitevsim.queues` trước `core` bị vòng import | `test_B6_*` |
| B7 | Nhẹ | `core/logical_coProcess.py:448-449` | hai log cuối mô phỏng bị đảo | quan sát log |
| B8 | Nhẹ | `core/logical_coProcess.py:111` | `context_switches` không bao giờ tăng | quan sát log |
| B9 | Thiết kế | `core/logical_coProcess.py:428, 439, 458` | chỉ nhường quyền 3 lần rồi coi như các LP đã chạy xong | xem bên dưới |
| B10 | Thiết kế | `core/logical_coProcess.py:351` | lỗi trong `handle_event` chỉ ghi log, không dừng mô phỏng | xem bên dưới |
| B11 | Trung bình | `core/event.py:22` | `Event` không có trường độ ưu tiên, trái mục 5.1 của đề (đã xử lý ở `sim/nbloop.py`) | `test_B11_*`, `TestPriority` |

## B1. LadderQueue quay vòng và lấy event sai thứ tự

- Chỉ số bucket = `int(t / bucket_width) % num_buckets` với `num_buckets = 1024`.
- Event có `t >= 1024 * bucket_width` rơi vào bucket có chỉ số nhỏ, nên bị lấy ra trước event sớm hơn.
- **Tái hiện:** với `bucket_width = 1.0`, đẩy vào các event t = 500, 1030, 10 thì nhận ra theo thứ tự 1030, 10, 500.
- **Ảnh hưởng:** dispatcher gặp event có `t > end_time` quá sớm nên dừng mô phỏng sớm; hoặc xử lý sai thứ tự nhân quả. Lỗi xảy ra **im lặng**, không báo gì.
- Ngay ví dụ `coroutine_network_sim` cũng chỉ an toàn vì `end_time = 1.0 < 1024 * 0.001`.
- **Nhóm xử lý:** luôn dùng `bk.safe_bucket_width(horizon)`. Giá trị này đặt bucket_width sao cho việc quay vòng chỉ xảy ra sau 4 × horizon. Mọi LP của nhóm còn tự kiểm tra timestamp không giảm (`CausalityError`).

## B2. `wait_for` mất tín hiệu đánh thức

- `handle_event` mặc định cất event vào `_pending_events`.
- `wait_for` (chờ một loại event) không xem `_pending_events`; chỉ `wait_for_multiple` có xem.
- Tin đến **trước** lúc LP bắt đầu chờ sẽ nằm mãi trong buffer, và LP chờ mãi.
- **Nhóm xử lý:** `NBProcess.recv()` luôn kiểm tra hộp thư trước khi tạo future.

## B3. Một event được giao hai lần

- Khi event đến, event loop vừa gọi `handle_event` (cất vào `_pending_events`) vừa `set_result` cho future đang chờ.
- Lần `wait_for_multiple` sau đó lấy lại đúng event cũ từ buffer.
- **Nhóm xử lý:** `NBProcess.deliver()` giao cho đúng MỘT nơi: hoặc một tác vụ đang chờ, hoặc hộp thư.

## B4. Timeout tính bằng thời gian thật

- `wait_for(timeout)` dùng `asyncio.wait_for`, còn `wait_for_multiple(timeout)` dùng `asyncio.wait`. Cả hai tính theo **giây đồng hồ thật**.
- Điều này trái với yêu cầu mục 5.1 của đề: thời gian mô phỏng phải tách khỏi thời gian thật.
- Hệ quả: kết quả phụ thuộc tốc độ máy, và khác nhau giữa bản Python có GIL và không GIL.
- Thêm nữa, khi hết giờ `asyncio.wait` không ném lỗi timeout, nên code rơi vào `RuntimeError("No future completed")`.
- **Nhóm xử lý:** timeout là một event `__TIMER__` trong hàng đợi mô phỏng (`NBProcess.recv(..., timeout=)`).

## B5. `EVENT_TIMEOUT_ERROR` chưa được định nghĩa

- Nhánh `except TIMEOUT_ERROR` của `wait_for_event` ném `EVENT_TIMEOUT_ERROR`, nhưng tên này không tồn tại.
- Hệ quả: chương trình gặp `NameError`. Lỗi bị nuốt vào log "LP task failed".

## B6. Vòng import

- `import bkitevsim.queues` trước khi import `bkitevsim.core` gây `ImportError (circular import)`.
- **Nhóm xử lý:** `common/bk.load()` luôn import `core` trước.

## B7, B8. Log và thống kê

- **B7:** khi còn LP sống thì in "All LPs terminated"; khi không còn LP nào thì lại in WARNING "stranded LPs: {}". Hai điều kiện bị đảo.
- **B8:** `stats["context_switches"]` không được tăng ở đâu cả, nên log luôn in `Switches: 0`.

## B9. Phát hiện "tĩnh lặng" bằng 3 lần `asyncio.sleep(0)`

- Event loop gốc nhường quyền đúng 3 lần rồi coi như các coroutine đã xử lý xong ở thời điểm hiện tại.
- Với một LP có nhiều tác vụ con (`gather`, `TaskGroup`, `as_completed`), một bước có thể cần nhiều hơn 3 lượt. Khi đó loop có thể tiến thời gian khi vẫn còn việc ở thời điểm cũ.
- `_lp_status` cũng chỉ theo dõi theo LP, không theo từng tác vụ.
- **Nhóm xử lý:** `NBEventLoop._drain()` nhường quyền cho tới khi hàng "ready" của asyncio rỗng. Đây là chi tiết nội bộ của CPython (`loop._ready`); nếu không có thì quay về cách nhường quyền 256 lần.

## B10. Lỗi bị nuốt

- `handle_event` ném lỗi thì loop gốc chỉ `logger.error` rồi chạy tiếp, nên kết quả sai mà không ai biết.
- **Nhóm xử lý:** `NBEventLoop` để lỗi nổi lên và dừng mô phỏng. Lỗi trong tác vụ con (`spawn`) được ghi lại qua done-callback và ném ra ở bước drain kế tiếp.

## B11. `Event` không có độ ưu tiên

- Mục 5.1 của đề yêu cầu event queue sắp theo **timestamp và độ ưu tiên**. `Event` (dataclass `order=True`) chỉ có `timestamp, sender_id, receiver_id, event_type, payload, event_id`; LadderQueue chỉ sắp theo timestamp.
- Hệ quả: không có cách nào chỉ định event nào được giao trước khi hai event cùng timestamp.
- **Nhóm xử lý (25/11/2026):** sửa ở tầng của nhóm, không sửa code của thầy. `NBProcess.send()` gắn thêm thuộc tính `priority` cho mỗi `Event` (tham số `priority`, hoặc bảng `PRIORITY` của lớp theo loại event, mặc định `DEFAULT_PRIORITY = 0`). `NBEventLoop._deliver_current_events()` lấy hết event tới hạn thành một lô và sắp ổn định theo độ ưu tiên trước khi giao; event cùng mức giữ thứ tự đưa vào. Khi không đặt ưu tiên, thứ tự giao giống hệt trước, nên các ma trận đã chạy không đổi. Test: `tests/test_nbloop.py::TestPriority` (5 test, gồm trường hợp phản hồi và timeout trùng đúng một thời điểm). `test_B11_*` vẫn giữ để ghi nhận lỗi của `Event` gốc.
