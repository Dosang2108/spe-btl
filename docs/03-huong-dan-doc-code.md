# Hướng dẫn đọc code, chạy mô phỏng và đọc metric

Tài liệu này giúp một thành viên tự hiểu code, tự chạy mô phỏng và tự giải thích kết quả. Nên đọc theo thứ tự: mục 1 đến 3 để chạy được, mục 4 đến 6 để hiểu code, mục 7 đến 9 để đọc và kiểm tra kết quả, mục 10 để tự kiểm tra hiểu biết.

Mọi chỗ dẫn `file:dòng` ứng với commit đã có tài liệu này; nếu code đổi, tìm theo tên hàm.

## 1. Repo này làm gì, trong một đoạn

Repo dùng **bộ mô phỏng sự kiện rời rạc (DES) bkitevsim của thầy** để mô phỏng các hệ thống bất đồng bộ theo ba cách tiếp cận thầy nêu: **event loop** (Python asyncio, Node.js), **multi kernel thread** (Bun nhiều Worker, Python bỏ GIL, Spring tắt virtual thread), **multi virtual thread** (Spring + Loom). Mỗi hệ thống được mô hình thành một **mạng hàng đợi**: request đi qua các trạm (event loop, core, thread pool, pool kết nối DB, trạm trễ I/O). Một client open-loop sinh request theo Poisson, đo độ trễ, thông lượng, tỉ lệ lỗi. Trước khi tin mô hình hệ thống, công cụ DES được kiểm chứng bằng 6 mô hình hàng đợi và mạng Jackson có lời giải giải tích.

Phân biệt hai khái niệm (thầy nhấn mạnh trên diễn đàn):
- **Hệ thống thật**: Node.js, Bun, Spring Loom chạy thật (phần `bench/`, chưa có code).
- **Mô phỏng**: mô hình hàng đợi của các hệ thống đó chạy trên bkitevsim. Bộ mô phỏng được viết bằng asyncio chỉ là cách hiện thực; điều đó không làm mô hình nào trở thành "asyncio".

## 2. Cài đặt và chạy thử

Yêu cầu: Python 3.11 trở lên, không cần thư viện ngoài. Thư mục bkitevsim đặt cạnh repo, một trong hai kiểu:

```
Colleague_project/
  hk261_spe_BKsyspeEvsim/bkitevsim/...      (một cấp)
  spe-btl/
```
hoặc `hk261_spe_BKsyspeEvsim (1)/hk261_spe_BKsyspeEvsim/bkitevsim/...` (hai cấp). Để chỗ khác thì đặt biến môi trường `BKITEVSIM_PATH`.

```
python manage.py check                     # in đường dẫn bkitevsim, phiên bản Python, GIL
python manage.py test                      # toàn bộ test, khoảng 110 giây
python manage.py runtime --runtime all --lam 0.9 --reps 3
```

Lệnh cuối chạy cả 8 mô hình, mỗi mô hình 3 lần lặp, in bảng `trung bình ± nửa độ rộng KTC 95%`. Mặc định workload và tham số runtime lấy từ `experiments/configs/runtime_compare_v2.json` (bật chia thời gian của kernel thread); dòng đầu in ra file cấu hình đang dùng. Ghi đè bằng cờ, ví dụ `--io-mean 200 --cpu-cv2 10`; `--config experiments/configs/runtime_compare.json` để dùng v1 (không chia thời gian, tham chiếu); `--config none` để dùng mặc định trong `models/runtimes/registry.py`.

Bảng lệnh đầy đủ ở `README.md`, mục "Lệnh chính".

## 3. Bản đồ thư mục

| Thư mục | Vai trò | Đọc khi |
|---|---|---|
| `common/` | `bk.py` nạp bkitevsim; `rng.py` luồng số ngẫu nhiên; `stats.py` bộ thống kê; `results.py` ghi CSV | luôn cần |
| `sim/` | `nbloop.py` lớp non-blocking trên event loop của thầy; `launch.py` ba cách khởi chạy; `BUGS.md` lỗi bkitevsim | muốn hiểu thời gian mô phỏng chạy thế nào |
| `models/queues/` | 6 mô hình một hàng đợi + công thức giải tích (`analytic.py`) | kiểm chứng công cụ DES |
| `models/network/` | mạng Jackson 2 trạm | kiểm chứng mạng hàng đợi |
| `models/runtimes/` | mô hình 8 hệ thống (+ `mq`) | phần chính của bài |
| `scenarios/` | `loadgen.py` client open-loop (kịch bản chính); `channel.py` blocking/non-blocking; `fanout.py` gather/as_completed/TaskGroup | muốn hiểu workload và cách đo |
| `experiments/` | file cấu hình thí nghiệm, `run_matrix.py`, `gil_compare.py` | chạy thí nghiệm có lưu log |
| `results/raw/` | CSV thô và `.meta.json`; **không sửa tay** | phân tích |
| `analysis/` | `metrics.md` định nghĩa metric, `summarize.py` bảng KTC 95% | viết báo cáo |
| `tests/` | verification và validation | kiểm tra code còn đúng |

## 4. Lõi mô phỏng: thời gian mô phỏng chạy thế nào

### 4.1 Hai lớp code

```
bkitevsim (của thầy, không sửa)            repo nhóm
  Event, LadderQueue                         common/bk.py: nạp, chọn bucket_width an toàn
  BkSysCoEventLoop  <---- kế thừa ----        sim/nbloop.py: NBEventLoop
  BkSysCoLogicalProcess <-- kế thừa --        sim/nbloop.py: NBProcess
                                                 ^ kế thừa
                               models/runtimes/base.py: RuntimeServer  (server)
                               scenarios/loadgen.py:    LoadClient     (client)
```

- **Event** (`bkitevsim/core/event.py`): một bản ghi `(timestamp, sender_id, receiver_id, event_type, payload)`.
- **LadderQueue**: hàng đợi sự kiện sắp theo timestamp. Có lỗi B1 (quay vòng): luôn dùng `bk.safe_bucket_width(horizon)`; `NBEventLoop` đã tự làm.
- **LP (logical process)**: một thực thể nhận event. Ở đây chỉ có 2 LP: client (id 1) và server (id 2). Bên trong mỗi LP có nhiều **tác vụ asyncio** (mỗi request một tác vụ).

### 4.2 Hai loại "thời gian"

- **Thời gian mô phỏng** (`self.now`, đơn vị ms trong mô hình runtime): chỉ tăng khi bộ lập lịch DES nhảy tới event kế tiếp. Mọi metric tính theo thời gian này.
- **Thời gian thật** (đồng hồ máy): chỉ dùng để đo tốc độ chạy của bộ mô phỏng (`run_wall_s`, `wall_time`). **Không bao giờ** được dùng để điều khiển mô phỏng: cấm `asyncio.sleep(giây thật)`, `asyncio.wait_for`, `time.time()` trong logic.

Một mô phỏng 5000 ms có thể chạy mất 2 giây thật hay 20 giây thật; kết quả mô phỏng phải giống hệt nhau. Đây là lý do kết quả không đổi giữa Python có GIL và không GIL (chỉ thời gian chạy thật đổi).

### 4.3 Vòng lặp chính: `NBEventLoop._run_async` (`sim/nbloop.py:105`)

Rút gọn:

```
tạo tác vụ cho mọi LP (coroutine_run)
drain()                                  # cho mọi tác vụ chạy tới khi đều đang chờ
lặp:
    nếu có event có timestamp == now:    # _deliver_current_events (dòng 86)
        giao từng event cho LP nhận (handle_event)
        drain(); continue
    nếu không: nhảy now tới min(event kế tiếp, mốc hẹn giờ sleep kế tiếp)   # code của thầy
              đánh thức các tác vụ đang sleep tới mốc đó
              nếu không còn gì trước end_time: dừng
    drain()
kết thúc: huỷ mọi tác vụ còn dở, gọi finalize()
```

**`_drain()` (dòng 62)** là điểm mấu chốt: nó nhường quyền cho asyncio (`await asyncio.sleep(0)`) lặp lại cho tới khi hàng "ready" của asyncio rỗng, tức là **mọi tác vụ đều đang chờ một future**. Chỉ khi đó thời gian mô phỏng mới được tiến. Code gốc của thầy chỉ nhường 3 lần (lỗi B9), không đủ khi một LP có nhiều tác vụ con.

Kiểm tra nhân quả: nếu một event được giao với timestamp nhỏ hơn event trước, ném `CausalityError` (dòng 95). Lỗi trong tác vụ được ném ra, không bị nuốt như code gốc (B10).

### 4.4 API non-blocking của `NBProcess` (`sim/nbloop.py:138`)

| Hàm | Ý nghĩa | Cơ chế |
|---|---|---|
| `self.now` | thời gian mô phỏng | đọc từ event loop |
| `send(to, type, payload, delay=0)` (dòng 175) | gửi **không chờ** | đẩy một `Event(now + delay)` vào LadderQueue |
| `await recv(type, timeout=None)` (dòng 209) | chờ một tin loại `type` | xem hộp thư trước (né B2); nếu trống tạo một `asyncio.Future`; nếu có timeout thì gửi cho chính mình một event `__TIMER__` |
| `await sleep(dt)` | tiêu tốn `dt` thời gian mô phỏng | đăng ký đánh thức ở `now + dt` với event loop của thầy |
| `spawn(coro)` (dòng 231) | tạo tác vụ con | `create_task` + done-callback ghi lỗi |
| `on_message(ev)` | xử lý tin **ngay lúc đến** | trả `True` nếu đã tiêu thụ tin |

Giao tin (`deliver`, dòng 192): mỗi tin chỉ giao cho **đúng một** nơi, hoặc tác vụ đang chờ lâu nhất, hoặc hộp thư (né B3).

**Timeout theo thời gian mô phỏng:** `recv(..., timeout=T)` gửi event `__TIMER__` hẹn ở `now + T`. Nếu tin đến trước, hẹn giờ bị bỏ qua; nếu `__TIMER__` đến trước, `_fire_timer` (dòng 224) đặt `SimTimeout` vào future.

### 4.5 Tài nguyên: `SimResource` (`sim/nbloop.py:257`)

Một trạm FIFO có `capacity` server: đây là "server" của lý thuyết hàng đợi.

- `await acquire(timeout=None)`: còn chỗ thì lấy ngay; hết chỗ thì xếp hàng (future). Có timeout (theo thời gian mô phỏng) cho trường hợp như Hikari `connectionTimeout`.
- `release()`: chuyển quyền thẳng cho người đứng đầu hàng, hoặc giảm `in_use`.
- `await use(dt)` = `acquire` + `sleep(dt)` + `release`: một lượt phục vụ.
- `RuntimeServer.hold(res, dt, quantum=None)` (`models/runtimes/base.py`) bọc các thao tác trên. `quantum=None` là `use(dt)` như trên (FIFO, chạy tới khi xong). `quantum=q` là **round-robin**: `acquire`, rồi lặp: chạy `q` ms, `release` (có người chờ thì server chuyển thẳng cho người đầu hàng), `acquire` lại (xếp cuối hàng; không ai chờ thì lấy lại ngay, không tốn thời gian mô phỏng), cho tới khi hết `dt`. Đây là chia thời gian của kernel thread (OS, GIL). Với RR, `Lq_cpu` tính cả thread bị preempt đang chờ lượt tiếp (số thread runnable đang chờ CPU), không chỉ request chưa được chạy lần nào.
- Thống kê theo thời gian: `busy` (số server bận) và `queue` (số người chờ), dùng `TimeWeighted`.

Trạm có `capacity=None` không tạo `SimResource`; `RuntimeServer.hold(None, dt)` chỉ `sleep(dt)`, tức **trạm trễ M/M/∞** (không ai phải chờ ai).

## 5. Luồng của một request, từng bước

Đây là phần quan trọng nhất để hiểu mọi mô hình. Ví dụ với `node`.

1. **Sinh request** (`scenarios/loadgen.py:114, 117`): `LoadClient.coroutine_run` gửi cho chính mình event `GEN` sau thời gian Exp(λ). Khi `GEN` đến, `on_message` tạo một tác vụ `_request(rid)` và hẹn `GEN` tiếp theo. Client **không chờ** request trước xong (open-loop).
2. **Lấy mẫu nhu cầu** (`_demand`): CPU ~ Exp(`cpu_mean`) (khi `cpu_cv2 > 1`: H2 cân bằng trung bình, xem mục 7), tách `cpu_pre = cpu × (1 − post_frac)` và `cpu_post = cpu × post_frac`; I/O ~ Exp(`io_mean`); loại I/O: `fs` với xác suất `p_fs`, còn lại `db` với xác suất `p_db`, ngược lại `http`. **Client lấy mẫu**, server chỉ quyết định xếp hàng ở đâu, nên mọi runtime nhận cùng chuỗi nhu cầu với cùng seed.
3. **Gửi** (`_send_call`, dòng 150): event `REQ` tới server, payload có `token` riêng (`T<rid>.<i>`).
4. **Chờ trả lời** (`_await_call`, dòng 155): `recv(token, timeout=1000)`. Hết giờ thì ghi `timeout` và đánh dấu token "chết": phản hồi đến muộn được đếm là `late_responses`.
5. **Server nhận** (`RuntimeServer.on_message`, `models/runtimes/base.py:76`): nếu số request trong server `n_in >= K` thì trả `reject` ngay; ngược lại tăng `n_in` và `accept` → `spawn(_serve(req))`: mỗi request một tác vụ.
6. **Server phục vụ** (`handle` của từng mô hình, mục 6): đi qua các trạm, ví dụ node: event loop `cpu_pre` → I/O → event loop `cpu_post`.
7. **Trả lời** (`finish`, dòng 112): giảm `n_in`, gửi event tên `token` về client với `status` là `ok` hoặc `error`.
8. **Client ghi kết quả** (`_request`, dòng 175): nếu request đến sau warm-up thì tăng `outcome[ok|timeout|reject|error]`; nếu `ok` thì ghi độ trễ `now − t0`.

Với `calls > 1`, một request gốc gửi nhiều lời gọi con và phối hợp bằng `mech`: `future` (chờ lần lượt), `gather`, `as_completed`, `taskgroup` (một lời gọi lỗi thì huỷ anh em). Cấu hình hiện tại dùng `calls = 1`, khi đó mọi `mech` cho kết quả giống hệt (có test).

## 6. Các mô hình runtime

Mọi mô hình kế thừa `RuntimeServer` (`models/runtimes/base.py:21`) và chỉ viết hàm `handle(req)`. Khác biệt giữa các hệ thống nằm hoàn toàn ở **request phải chiếm trạm nào, giữ trạm nào trong lúc chờ I/O**.

| Runtime | File:dòng | Trạm CPU | Lúc chờ I/O có giữ gì không | Giới hạn khác |
|---|---|---|---|---|
| `asyncio`, `node` | `event_loop.py:67` | event loop 1 server | không (I/O mạng là trạm trễ); `fs` dùng thread pool (8 / 4) | `io_pool` cho DB |
| `node_cluster` | `event_loop.py:67` | 4 event loop riêng, chia round-robin | không | pool riêng mỗi process |
| `bun` | `kernel_thread.py` (`_handle_loop`) | 4 event loop (Worker) + 4 core dùng chung | không | pool `fs` chung 16 |
| `py_nogil` | `kernel_thread.py` (`_handle_blocking`) | 4 core, RR 2,25 ms (v2) | **giữ thread**, nhưng không giữ core | thread không giới hạn; `spawn_cost` (mặc định 0) |
| `py_gil` | `kernel_thread.py` (`_handle_blocking`) | **GIL = 1 server**, RR 5 ms (v2) | giữ thread, nhả GIL | `spawn_cost` (mặc định 0) |
| `spring` | `kernel_thread.py` (`SpringPlatformThreads.handle`) | 4 core, RR 2,25 ms (v2) | **giữ thread Tomcat** (200) | Hikari 50, `db_timeout` |
| `loom` | `virtual_thread.py` (`handle`) | 4 carrier, FIFO, không chia thời gian | không giữ carrier (unmount); nếu bị pin (`p_pin`, JDK < 24) thì giữ carrier suốt request (`_handle_pinned`, dòng 62) | Hikari 50 |
| `mq` | `message_queue.py` | `consumers` | ca kiểm chứng M/M/c/K | |

Sơ đồ hàng đợi chi tiết, bảng tham số có nguồn và giả định nằm ở `models/runtimes/README.md`.

`cpu_scale`, `io_scale` (mọi runtime trừ `mq`) nhân vào thời gian CPU / I/O. Đây là chỗ đưa **tốc độ thực thi thật** của từng hệ thống vào mô hình, chỉ được điền từ số đo; hiện đều là 1.0, nên kết quả chỉ so sánh **cấu trúc hàng đợi**.

RR 2,25 ms và 5 ms chỉ có khi bật `quantum` (file `runtime_compare_v2.json`; mặc định của `registry.py` là `None` = FIFO). Nguồn: GIL nhả theo `sys.getswitchinterval()` = 5 ms; Linux EEVDF với 4 core có lát 0,75 ms × (1 + ilog2 4) = 2,25 ms; JEP 444 nói scheduler của virtual thread không chia thời gian; Node.js chạy callback tới khi xong (chi tiết ở `models/runtimes/README.md`).

**Hệ quả cần hiểu trước khi đọc kết quả:**
- Với `runtime_compare.json` (v1, không bật quantum) một số cặp cho kết quả **giống hệt từng chữ số** cùng seed, vì cấu trúc trùng nhau:
  - `py_nogil` ≡ `loom`: thread không giới hạn, 4 core, chờ I/O không chiếm core, đó đúng là cấu trúc của virtual thread.
  - `py_gil` ≡ `node` (≈ `asyncio`): GIL là 1 server CPU FIFO, giống một event loop.
  - `spring` ≈ `loom` khi 200 thread chưa bị dùng hết (I/O ngắn). Với `--io-mean 200` hai cái tách hẳn (mục 11, bài 3).
- Với `runtime_compare_v2.json` các cặp tách theo cơ chế: chia thời gian (kernel thread so với Loom và event loop: head-of-line blocking khi request nặng CPU), trần thread (spring), pool fs (node 4, asyncio 8 so với py_gil không có), và `spawn_cost`, `p_pin` khi quét bằng ba file nhỏ (`py_thread_cost.json`, `loom_pinning.json`, `spring_threads.json`).
- Nhưng với CPU Exp, chia thời gian gần như KHÔNG đổi trung bình (lý thuyết: mọi kỷ luật bảo toàn công việc không dùng cỡ job có cùng L, W, U khi phục vụ mũ; chỉ đuôi khác). Phải nhìn `cpu_cv2 = 10` (một ít request rất nặng) và đuôi (p99, `Lq_cpu`), không chỉ `latency_mean` ở `cpu_cv2 = 1`.
- Vẫn trùng hoặc gần trùng, và đúng theo mô hình: `spring` ≡ `py_nogil` khi 200 thread chưa đầy và `spawn_cost = 0` (cùng loại kernel thread, cùng scheduler; khác thật nằm ở trần thread, chi phí tạo thread, tốc độ thực thi `cpu_scale` chờ `bench/`); `node` ≡ `asyncio` khi pool fs không có hàng chờ; mọi runtime cùng nghẽn ở pool DB 50 khi tải DB vượt 50 (khi đó khác biệt bị che).

Đây không phải lỗi code mà là điều mô hình nói. Khi viết báo cáo phải giải thích được vì sao, và chọn factor làm lộ khác biệt.

## 7. Số ngẫu nhiên, seed, warm-up

- **CRN (Common Random Numbers)** (`common/rng.py`): mỗi nguồn ngẫu nhiên là một luồng riêng theo tên (`arrival`, `cpu`, `io`, `io_kind`, `io_db`, `pin:loom`, `cpu_branch` (chỉ khi `cpu_cv2 > 1`: chọn nhánh H2), ...), khởi tạo từ `sha256(seed:tên)`. Cùng seed thì cùng chuỗi, bất kể runtime nào. So sánh hai runtime cùng seed là so sánh cặp, phương sai nhỏ hơn.
- Khi `cpu_cv2 = 1` (mặc định) `_demand` không rút thêm số nào; `cpu_cv2 > 1` rút 1 số `cpu_branch` rồi vẫn đúng 1 số `cpu`, nên luồng `cpu` giữ nguyên số lần rút giữa các mức `cpu_cv2`.
- `_demand` luôn rút cả `io_kind` lẫn `io_db` dù không cần, để chuỗi số không lệch giữa các cấu hình.
- **Warm-up**: event `WARMUP` ở `t = warmup` xoá thống kê theo thời gian của server; client chỉ tính request có `t0 >= warmup`. Mọi metric tính trên khoảng `span = horizon − warmup`.
- **Lặp lại**: mỗi lần lặp dùng một seed khác (`seed, seed+1, ...`); mỗi lần cho một giá trị metric; KTC 95% tính qua các lần lặp bằng phân phối t (`common/stats.py: mean_ci`).

## 8. Metric: định nghĩa, nơi tính, cách đọc

Định nghĩa đầy đủ ở `analysis/metrics.md`. Metric của kịch bản chính (`scenarios/loadgen.py: run`) và server (`RuntimeServer.results`, `base.py:121`):

| Metric | Công thức trong code | Đơn vị | Đọc thế nào |
|---|---|---|---|
| `X` (goodput) | số request `ok` / span | request/ms | **metric chính**: chỉ tính thành công. Nhân 1000 để ra request/giây |
| `X_all` | số request đã có kết quả (ok + timeout + reject + error) / span | request/ms | thông lượng gồm cả lỗi; so với `X` để thấy bao nhiêu là "trả lỗi nhanh" |
| `latency_mean`, `latency_p95`, `latency_p99` | thời gian từ lúc gửi tới lúc nhận `ok`; phân vị nearest-rank | ms | **chỉ request ok**; khi mọi request timeout thì là `nan` |
| `P_timeout`, `P_reject`, `P_error` | số request loại đó / `arrivals` | tỉ lệ | không phục vụ được / phục vụ sai |
| `arrivals, ok, timeouts, rejects, errors, in_flight` | đếm | request | bảo toàn: `arrivals = ok + timeouts + rejects + errors + in_flight` |
| `late_responses` | phản hồi đến sau khi client đã bỏ | request | server làm việc vô ích |
| `L_server` | trung bình theo thời gian số request trong server | request | dùng kiểm tra định luật Little |
| `u_<nhóm>` | (trung bình theo thời gian số server bận) / tổng sức chứa của nhóm | tỉ lệ | mức bận của trạm: `u_cpu`, `u_threads`, `u_db`, `u_pool`, `u_loop`, `u_io` |
| `Lq_<nhóm>` | trung bình theo thời gian số người chờ ở nhóm | request | nút cổ chai có `Lq` lớn |
| `db_timeouts`, `pinned` | đếm | lần / request | Spring, Loom |
| `events`, `run_wall_s` | số event, giây thật | | **tốc độ của bộ mô phỏng**, không phải của hệ thống; không đưa vào kết luận về hệ thống |

Ô trống trong CSV nghĩa là runtime đó không có trạm tương ứng.

### Các bẫy khi đọc

1. **`u_cpu` không cùng nghĩa giữa các runtime.** Với `node`, `asyncio` là mức bận của **1 event loop**; với `py_gil` là mức bận của **GIL**; với `py_nogil`, `spring`, `loom`, `bun` là mức bận trung bình của **4 core**; với `node_cluster` là trung bình 4 event loop. `u_cpu = 0.9` ở node nghĩa là gần bão hoà; `u_cpu = 0.22` ở loom cùng tải nghĩa là 4 core đang dùng 0.9 core.
2. **Quá tải làm goodput sụp về 0.** Khi λ vượt năng lực trạm nghẽn (event loop 1 server với CPU 1 ms chịu tối đa 1 request/ms), hàng chờ dài ra mãi, mọi request đều vượt timeout 1000 ms: `X = 0`, `latency = nan`, `u_cpu = 1`. `P_timeout` không bằng 1 vì nhiều request còn `in_flight` lúc kết thúc.
3. **Quá tải thì kết quả phụ thuộc horizon.** Hệ thống không ổn định không có trạng thái dừng; ví dụ node ở λ = 1.2 cho `X ≈ 0.63` với horizon 5000 nhưng sẽ giảm khi horizon dài hơn. Chỉ so sánh được khi ghi rõ horizon, hoặc chỉ so ở vùng ổn định.
4. **`±` là nửa độ rộng KTC 95% qua các lần lặp**; `±nan` khi `--reps 1`. Hai cấu hình có KTC chồng nhau thì chưa kết luận được khác nhau (nên so cặp cùng seed).
5. **p99 cần nhiều mẫu.** Với vài nghìn request mỗi lần chạy, p99 dao động lớn (KTC rộng); dùng horizon dài hơn khi báo p99.

## 9. Kiểm tra nhanh một kết quả có hợp lý không

Trước khi tin một con số, kiểm tra:

| Kiểm tra | Cách | Ví dụ |
|---|---|---|
| Bảo toàn | `arrivals = ok + timeouts + rejects + errors + in_flight` | có test `test_conservation_under_overload` |
| Định luật Little | `L_server ≈ X_all × thời gian trung bình trong server` (khi ít lỗi thì ≈ `X × latency_mean`) | node λ = 0.7, không I/O: `X × W = 2.185`, `L_server = 2.189` |
| Giới hạn năng lực | `X ≤ min(c / E[thời gian giữ trạm])` của trạm nghẽn | 4 core, CPU 1 ms: `X ≤ 4`; 200 thread Tomcat, mỗi request giữ ≈ 51 ms: `X ≤ 3.9` |
| Mức bận | `u = λ × E[thời gian phục vụ] / c` khi ổn định | node λ = 0.7, CPU 1 ms: `u ≈ 0.70` |
| Ca suy biến khớp giải tích | đặt tham số để mô hình thành M/M/c đã biết | mục 10, bài 1; bảng "Ca suy biến" trong `models/runtimes/README.md` |

## 10. Thí nghiệm, log thô và phân tích

```
python manage.py matrix experiments/configs/runtime_compare_v2.json   # chạy ma trận (960 lần), ghi results/raw/
python manage.py summarize "results/raw/runtime_compare_v2__*.csv" --by runtime,lam,io_mean,cpu_cv2 --metrics X,latency_mean,P_timeout
```

- `runtime_compare.json` (v1) giữ làm tham chiếu không chia thời gian. Ba file nhỏ `spring_threads.json`, `loom_pinning.json`, `py_thread_cost.json` quét tham số riêng một runtime (runner truyền factor tham số runtime cho MỌI runtime trong file, nên file chỉ chứa runtime đó).
- File cấu hình có `fixed` (tham số cố định, kể cả `runtime_params` cho từng runtime), `factors` (mọi tổ hợp được chạy), `replications`, `seed0`. Mọi tổ hợp dùng chung bộ seed (CRN).
- Mỗi lần chạy ghi một CSV (mỗi dòng một lần lặp) và một `.meta.json` (commit, có thay đổi chưa commit không, cấu hình đầy đủ, phiên bản Python, GIL, CPU). Nên commit trước khi chạy để `git_dirty = false`.
- Không sửa, không xoá file trong `results/raw/`. Lần chạy bị loại thì ghi lý do vào `results/EXCLUDED.md`.
- Sau khi đã chạy thí nghiệm chính, không sửa file cấu hình; cần đổi thì tạo file mới với `name` mới.

### Verification và validation trong `tests/`

| File | Loại | Kiểm tra gì |
|---|---|---|
| `test_bkitevsim_bugs.py` | bằng chứng lỗi | các lỗi B1, B2, B3, B5, B6, B11 của bkitevsim vẫn còn |
| `test_nbloop.py` | verification | không mất tín hiệu đánh thức, giao đúng một lần theo FIFO, timeout theo thời gian mô phỏng, gather / TaskGroup, tài nguyên FIFO, lỗi nổi lên, cùng seed cho kết quả giống hệt |
| `test_runtimes.py` | validation + verification | mỗi runtime ở ca suy biến khớp công thức (M/M/1, M/M/c, M/M/c/K, M/M/∞; M/G/1 Pollaczek-Khinchine và M/G/1-PS cho `cpu_cv2`, `quantum`, `spawn_cost`); tham số mới ở mặc định giống hệt code cũ; cùng seed cho kết quả giống hệt giữa các launcher, giữa các `mech` khi `calls = 1`; bảo toàn; timeout |
| `test_validation.py` | validation | 6 mô hình hàng đợi, mạng Jackson, channel, fanout so với giải tích |

Verification: "xây đúng hệ thống" (code làm đúng điều mình định). Validation: "xây đúng cái cần xây" (mô hình khớp với lý thuyết; về sau khớp với số đo hệ thống thật).

## 11. Bài tập tự kiểm tra

Các số dưới đây là kết quả chạy thật (Python 3.12, Linux); chạy lại cùng lệnh phải ra cùng số vì seed cố định.

**Bài 1. Node.js không I/O là M/M/1.**
```
python manage.py runtime --runtime node --lam 0.7 --io-mean 0 --post-frac 0 --reps 5 --horizon 6000
```
Kết quả: `X = 0.703 ± 0.006`, `latency_mean = 3.21 ± 0.23`, `u_cpu = 0.703`. Giải tích M/M/1 với λ = 0.7, µ = 1: `W = 1/(µ − λ) = 3.33 ms`, `U = 0.7`. Câu hỏi: vì sao phải đặt `--post-frac 0` thì mới là M/M/1 đúng nghĩa? (Gợi ý: với `post_frac > 0`, mỗi request vào event loop hai lần, xen giữa là I/O.)

**Bài 2. Quá tải.**
```
python manage.py runtime --runtime node --lam 1.2 --reps 3
```
Kết quả: `X = 0.63`, `latency_mean = 582 ms`, `P_timeout = 0.26`, `u_cpu = 1.0`. Câu hỏi: vì sao `X` nhỏ hơn λ và nhỏ hơn cả 1 (năng lực event loop)? Tăng `--horizon 20000` thì `X` thay đổi thế nào, vì sao?

**Bài 3. Thread chặn và virtual thread.**
```
python manage.py runtime --runtime spring --lam 1.5 --io-mean 200 --reps 1 --horizon 3000
python manage.py runtime --runtime loom   --lam 1.5 --io-mean 200 --reps 1 --horizon 3000
```
Kết quả: spring `X = 0.83`, `latency_mean = 615 ms`; loom `X = 1.34`, `latency_mean = 201 ms`. Câu hỏi: tính giới hạn thông lượng của 200 thread Tomcat khi mỗi request giữ thread khoảng 200 ms (định luật Little). Với `--io-mean 50` thì vì sao hai runtime gần như bằng nhau?

**Bài 4. Đọc code.** Trả lời bằng cách chỉ ra dòng code:
1. Ở đâu client quyết định một request là `timeout`, và phản hồi đến sau đó đi đâu?
2. Vì sao `recv` phải xem hộp thư trước khi tạo future? Lỗi nào của bkitevsim gốc liên quan?
3. Trong `SpringLoom`, chỗ nào khiến chờ I/O không chiếm carrier, và chỗ nào làm ngược lại khi bị pin?
4. Với `runtime_compare.json` (v1) vì sao `py_nogil` và `loom` cho kết quả giống hệt nhau? Cơ chế nào trong v2 làm chúng khác nhau (gợi ý: `quantum`), và vì sao với `--cpu-cv2 1` khác biệt vẫn rất nhỏ còn `--cpu-cv2 10` thì lộ rõ ở tải CPU cao?

## 12. Hạn chế đã biết (nên nêu trong báo cáo)

- Mọi `cpu_scale`, `io_scale` đang là 1.0 vì chưa có số đo hệ thống thật (`bench/` chưa có code): kết quả chỉ so sánh cấu trúc hàng đợi, không so sánh tốc độ thực thi.
- Kernel thread đã có chia thời gian (round-robin `quantum`), nhưng chưa có chi phí chuyển ngữ cảnh, chi phí tạo thread có số đo (`spawn_cost` chỉ là mức quét), giới hạn số thread của hệ điều hành (vấn đề #23). Bun chưa chia thời gian khi số Worker vượt số core.
- RR trên một hàng chung chỉ là xấp xỉ của Linux EEVDF (runqueue mỗi core, task vừa thức dậy được ưu tiên) và của GIL (OS chọn thread nhận GIL); với phục vụ mũ, thời gian đáp ứng trung bình như FIFO, nên khác biệt chỉ lộ khi `cpu_cv2 > 1`. `cpu_cv2`, `spawn_cost`, `p_pin` không có số đo, chỉ là mức quét.
- Event chưa có độ ưu tiên (lỗi B11); các mô hình hiện tại không cần.
- Lỗi giao tiếp mới ở mức kịch bản (timeout, reject, hết giờ chờ kết nối DB, `p_loss` trong `fanout.py`), chưa ở lớp nền.
