# models/runtimes – Mô hình DES của các hệ thống bất đồng bộ

**Người phụ trách:** TV2 (Spring Loom, Spring tắt virtual thread, Python bỏ GIL / có GIL), TV3 (Python asyncio, Node.js, cluster, Bun), TV1 (hàng đợi tin nhắn, ca kiểm chứng).
**Review chéo (theo bảng vai trò của kế hoạch):** TV1 duyệt phần của TV2, TV2 duyệt phần của TV3, TV4 duyệt phần của TV1.

Đề hk261: dùng event simulator (bkitevsim) để mô phỏng các hệ thống có giao tiếp bất đồng bộ / hoạt động bất đồng bộ. Theo thầy, có ba cách tiếp cận: event loop, multi kernel thread, multi virtual thread. Folder này chứa **mô hình DES** của các hệ thống đó; nó không phải hệ thống thật. Hệ thống thật được chạy và đo riêng (phần A của kế hoạch, folder `bench/`), số đo dùng để hiệu chỉnh tham số và đối chiếu với mô phỏng. Bộ mô phỏng được viết bằng asyncio chỉ là cách hiện thực, giống trình biên dịch Go viết bằng Go; nó không làm mô hình nào trở thành "asyncio".

Mỗi mô hình là một LP non-blocking (`sim.nbloop.NBProcess`) chạy trên `NBEventLoop`; event queue của loop dùng `bk.safe_bucket_width(horizon)` để né lỗi B1. Client sinh tải nằm ở `scenarios/loadgen.py`. Đơn vị thời gian là **mili giây**; λ tính bằng request/ms.

## Ba cách tiếp cận và file tương ứng

| Cách tiếp cận | File | Hệ thống chính | Mốc so sánh |
|---|---|---|---|
| Event loop | `event_loop.py` | `asyncio` (Python asyncio), `node` (Node.js 1 process) | `node_cluster` (Node.js cluster: nhiều process, mỗi process một event loop) |
| Multi kernel thread | `kernel_thread.py` | `bun` (Bun, nhiều Worker, mỗi Worker là một kernel thread có event loop riêng), `py_nogil` (Python 3.13t bỏ GIL, mỗi request một thread) | `py_gil` (Python có GIL), `spring` (Spring tắt virtual thread, mỗi request một kernel thread Tomcat) |
| Multi virtual thread | `virtual_thread.py` | `loom` (Spring + Loom, có biến thể pinning) | `spring` |
| Ngoài ba nhóm | `message_queue.py` | `mq` (hàng đợi tin nhắn M/M/c/K, ca kiểm chứng buffer) | – |
| Lớp chung | `base.py`, `registry.py` | nhận REQ, kiểm tra sức chứa K, pool DB, thống kê; bảng tên runtime và nhóm | – |

Mỗi mốc so sánh khác hệ thống chính tương ứng ở đúng một điểm: `node_cluster` so với `bun` (process thay cho thread), `py_gil` so với `py_nogil` (bật GIL), `spring` so với `loom` (kernel thread thay cho virtual thread). Cột `group` trong CSV ghi nhóm của từng dòng.

## Workload chung

Client lấy mẫu nhu cầu tài nguyên của từng request (cùng seed thì cùng workload cho mọi runtime):

| Nhu cầu | Phân phối | Ý nghĩa |
|---|---|---|
| `cpu` | Exp(trung bình `cpu_mean`) | thời gian CPU; phần `post_frac` chạy sau I/O (callback hoàn tất, serialize response) |
| `io` | Exp(trung bình `io_mean`) | thời gian chờ I/O |
| `io_kind` | `fs` với xác suất `p_fs`; còn lại `db` với xác suất `p_db`, ngược lại `http` | `db`: truy vấn DB qua pool kết nối; `http`: gọi dịch vụ khác; `fs`: file, crypto |

## Sơ đồ hàng đợi từng runtime

```
EVENT LOOP
asyncio, node  (1 process, 1 event loop)
  REQ --> [event loop: 1 server, FIFO] cpu_pre
            -> I/O db, http: trạm trễ M/M/inf (io_pool=N nếu muốn giới hạn như pool của driver)
            -> I/O fs: [thread pool phụ: c = pool_size]  node: libuv 4;  asyncio: default executor 8
          --> [event loop: 1 server, FIFO] cpu_post -> trả lời

node_cluster  (N process, mỗi process là một bản "node" ở trên; N <= cores)
  REQ --dispatch rr | random--> process i

MULTI KERNEL THREAD
bun  (mode="loop": `threads` Worker, mỗi Worker là một kernel thread có event loop riêng)
  REQ --dispatch rr | random--> thread i
        [event loop thread i: 1 server] + [cores: c = cores, chung]  cpu_pre
        -> I/O http, db: trạm trễ (db qua io_pool nếu có); fs: [thread pool chung: c = pool_size]
        [event loop thread i] + [cores]  cpu_post -> trả lời
  số thread được vượt số core: thread chờ core

py_nogil, py_gil  (mode="blocking": mỗi request giữ 1 thread; threads=None là mỗi request một thread mới)
  REQ --> [threads: c = threads, mặc định không giới hạn] --giữ thread suốt request-->
            CPU [py_nogil: c = cores | py_gil: GIL, 1 server] -> I/O (thread bị chặn, không giữ GIL) -> CPU

spring  (Spring MVC + Tomcat, tắt virtual thread)
  REQ --K--> [Tomcat threads: c = threads] --giữ thread suốt request-->
               CPU [cores, FIFO] -> I/O -> CPU [cores, FIFO] -> trả lời
               I/O db  : [Hikari: c = db_pool, chờ tối đa db_timeout -> lỗi], giữ kết nối io ms
               I/O http, fs: thread bị chặn io ms

MULTI VIRTUAL THREAD
loom  (Spring + virtual thread)
  REQ --K--> mỗi request một virtual thread (không giới hạn)
               CPU [carrier: c = cores, FIFO] -> I/O (KHÔNG giữ carrier) -> CPU [carrier]
               I/O db  : [Hikari: c = db_pool]; http, fs: trạm trễ
               pinning (xác suất p_pin, chỉ khi jdk < 24): giữ carrier từ đầu tới cuối, kể cả lúc chờ I/O

NGOÀI BA NHÓM
mq    REQ --K--> [buffer FIFO, giữ thứ tự đến] --> [c = consumers] xử lý cpu + io -> trả lời
```

## Bảng tham số

| Tham số | Runtime | Đơn vị | Mặc định | Miền giá trị | Lý do / nguồn |
|---|---|---|---|---|---|
| `threads` | spring | thread | 200 | ≥ 1 | Tomcat `maxThreads` mặc định 200 [1] |
| `threads` | py_nogil, py_gil | thread | None (mỗi request một thread) | ≥ 1 hoặc None | `http.server.ThreadingHTTPServer` tạo một thread cho mỗi request [10]; đặt N để mô phỏng `ThreadPoolExecutor` (mặc định `min(32, số CPU + 4)` = 8 [7]) và quét |
| `threads` | bun | Worker (kernel thread) | 4 | ≥ 1 | một Worker cho mỗi core của máy giả định; mỗi Worker chạy trên một thread riêng [8]. Quét 1, 2, 4, 8 |
| `K` | spring, loom | request | 8192 + 100 | ≥ threads hoặc None | Tomcat NIO `maxConnections` 8192 + `acceptCount` 100 [1] |
| `cores` | spring, loom, node_cluster, bun, py_* | core | 4 | ≥ 1 hoặc None (vô hạn) | máy giả định 4 core; với loom là số carrier (mặc định của scheduler bằng số processor) [3] |
| `gil` | py_nogil, py_gil | – | False / True | True, False | bản 3.13t tắt GIL [9]; có GIL thì chỉ một thread chạy bytecode tại một thời điểm |
| `mode` | bun, py_* | – | loop / blocking | `loop`, `blocking` | `loop`: mỗi kernel thread có event loop riêng; `blocking`: mỗi request giữ một thread |
| `db_pool` | spring, loom | kết nối | 50 | ≥ 1 hoặc None | HikariCP mặc định 10 [2]; nhóm lấy 50 theo `src/main/resources/application.yml` của repo so sánh (`maximum-pool-size: 50`) |
| `db_timeout` | spring, loom | ms | 30000 | > 0 hoặc None | HikariCP `connectionTimeout` mặc định 30000 ms [2] |
| `p_pin` | loom | xác suất | 0 | [0, 1] | không có số đo nên để là tham số và quét; pinning do `synchronized` [3] |
| `jdk` | loom | phiên bản | 21 | 21, 24, ... | từ JDK 24 `synchronized` không còn ghim carrier [4] |
| `pool_size` | node, node_cluster | thread | 4 | ≥ 1 | libuv thread pool mặc định 4, đổi bằng `UV_THREADPOOL_SIZE` [5] |
| `pool_size` | asyncio | thread | 8 | ≥ 1 | default executor của asyncio là `ThreadPoolExecutor` mặc định [7] |
| `pool_size` | bun | thread | 4 (cấu hình so sánh: 16) | ≥ 1 | tổng số thread I/O file, chia chung cho mọi Worker. Chưa có nguồn cho kích thước thật; `runtime_compare.json` đặt 16 = 4 × 4 để bằng tổng của node_cluster, nên bun và node_cluster chỉ khác nhau ở process hay thread |
| `io_pool` | node, asyncio, bun, py_*, node_cluster | kết nối | None (cấu hình so sánh: 50; node_cluster 12 mỗi process) | ≥ 1 hoặc None | giới hạn số truy vấn DB (`io_kind = db`) đồng thời, như pool của driver DB. `runtime_compare.json` đặt 50 để **bằng `db_pool` của Spring/Loom**, nên mọi runtime có cùng giới hạn kết nối DB; với node_cluster mỗi process có pool riêng nên đặt 12 × 4 = 48 |
| `workers` | node_cluster | process | 4 | 1 .. cores | mỗi worker một core; cluster nhiều worker hơn core chưa được mô hình hoá |
| `dispatch` | node_cluster, bun | – | `rr` | `rr`, `random` | primary của cluster chia round-robin trên mọi nền tảng trừ Windows [6]; với bun là cách ứng dụng chia việc cho Worker |
| `cpu_scale`, `io_scale` | mọi runtime trừ mq | hệ số | 1.0 | > 0 | khác biệt tốc độ thực thi giữa các hệ thống; chỉ điền từ số đo của phần A (hệ thống thật), không đoán |
| `consumers` | mq | consumer | 1 | 1 .. K | số tiến trình lấy tin ra xử lý |

## Giả định (mỗi giả định có nguồn hoặc được đưa thành tham số)

1. Kernel thread của Spring bị **giữ** trong suốt request, kể cả lúc chờ I/O (mô hình thread-per-request của Tomcat) [1]. Thread của `py_*` cũng vậy (I/O chặn thread); mặc định mỗi request một thread như `ThreadingHTTPServer` [10].
2. CPU của các thread được mô hình là trạm FIFO `cores` server. Hệ điều hành thật chia thời gian (processor sharing); với thời gian phục vụ mũ, M/M/1 FIFO và PS có cùng thời gian đáp ứng trung bình, còn với nhiều core đây là xấp xỉ. Cần ghi điều này vào báo cáo.
3. Scheduler của virtual thread là ForkJoinPool chạy chế độ FIFO, số carrier mặc định bằng số processor; khi virtual thread chờ I/O mạng nó unmount và carrier rảnh [3].
4. Pinning: virtual thread chạy trong khối `synchronized` mà bị chặn thì giữ carrier (JDK 21) [3]; JDK 24 bỏ việc này [4]. Tỉ lệ request bị pin là tham số `p_pin`.
5. File I/O của virtual thread: JDK bù bằng cách tạm tăng số carrier, nên mô hình coi như không giữ carrier [3].
6. Node.js và Python asyncio chạy code ứng dụng trên một event loop (1 server); Node.js đẩy fs, `dns.lookup`, crypto, zlib sang libuv thread pool [5], asyncio đẩy việc chặn sang default executor qua `run_in_executor` / `to_thread` [7]; I/O mạng không dùng thread pool.
7. Bun được xếp vào multi kernel thread theo cách phân loại của thầy: ứng dụng chạy `threads` Worker, mỗi Worker là một kernel thread có event loop riêng [8], các thread chia chung `cores` core và một thread pool I/O file. Với `threads=1` mô hình trùng Node.js 1 process (có test). Mọi khác biệt về tốc độ của Bun so với Node.js là tham số `cpu_scale`, `io_scale`.
8. GIL được mô hình là trạm 1 server FIFO cho phần CPU; thread đang chờ I/O nhả GIL. CPython thật chuyển GIL theo chu kỳ (`sys.getswitchinterval()`, mặc định 5 ms), gần với processor sharing hơn FIFO; như giả định 2, thời gian đáp ứng trung bình không đổi khi phục vụ mũ.

## Ca suy biến dùng để validation (`tests/test_runtimes.py`)

| Runtime | Cấu hình | Phải khớp |
|---|---|---|
| node | I/O = 0 | M/M/1 (W, U, L) |
| node | CPU = 0, mọi I/O là fs | M/M/4 trên libuv pool |
| node | CPU = 0, I/O mạng | M/M/∞: W = E[io] |
| node_cluster | 2 worker, `dispatch=random`, I/O = 0 | 2 hàng M/M/1 độc lập, mỗi hàng λ/2 |
| asyncio | CPU = 0, mọi I/O là fs | M/M/8 trên default executor |
| bun | `threads = 1` | giống hệt node (metric phía client), cùng seed |
| bun | 4 thread, 1 core, I/O = 0 | W và U như M/M/1 |
| bun | 2 thread, `cores=None`, `dispatch=random`, I/O = 0 | 2 hàng M/M/1 độc lập |
| bun | `threads=1`, `cpu_scale = 0.5`, I/O = 0 | M/M/1 với µ = 2 |
| py_nogil | `cores=None`, I/O = 0, 3 thread | M/M/3 |
| py_nogil | mỗi request một thread, 2 core, I/O = 0 | M/M/2 trên core |
| py_gil | I/O = 0, mỗi request một thread, 4 core | M/M/1 (GIL là nút cổ chai) |
| py_gil | CPU = 0, I/O mạng, 2 thread | M/M/2 trên thread, GIL rảnh |
| spring | `cores=None`, I/O = 0, K vô hạn | M/M/c với c = threads (W, U, Lq) |
| spring | như trên, K hữu hạn | M/M/c/K (P_block, L) |
| spring | pool DB 1 kết nối, `db_timeout` nhỏ | có lỗi do hết giờ chờ kết nối |
| loom | I/O = 0, không pin | M/M/c với c = cores |
| loom | CPU = 0, không pin | carrier không bận, W = E[io] |
| loom | CPU = 0, `p_pin = 1`, JDK 21 | M/M/c trên carrier, phục vụ = io |
| loom | `p_pin = 1`, JDK 24 | giống hệt không pin, cùng seed |
| loom | `cpu_scale = 0.5`, I/O = 0, 2 core | M/M/2 với µ = 2 |
| loom | CPU = 0, `io_scale = 2` | W = 2 × E[io] |
| spring | `cpu_scale = 0.5`, I/O = 0, 2 thread, `cores=None` | M/M/2 với µ = 2 |
| spring, loom | `cpu_scale = io_scale = 1` | giống hệt khi không truyền, cùng seed |
| mq | 1 consumer, K = 3, I/O = 0 | M/M/1/K (P_block, L, U) |

## Lệnh

```
python manage.py runtime --runtime main --lam 0.9 --reps 3     # 5 hệ thống chính
python manage.py runtime --runtime all --lam 0.9 --reps 3      # thêm 3 mốc so sánh
python manage.py runtime --runtime loom --lam 2 --launcher runner
python manage.py matrix experiments/configs/runtime_compare.json
```

## Việc còn lại

- [ ] TV2, TV3: vẽ sơ đồ hàng đợi trên thành hình cho báo cáo Phase 1.
- [ ] TV2: quét `p_pin` và `jdk` (biến thể pinning); quét `threads` để thấy khi nào thread pool là nút cổ chai (spring 200, py_* với pool 8: với I/O 50 ms, 8 thread chỉ chịu được khoảng 0,16 request/ms).
- [ ] TV3: quét `threads` của bun (1, 2, 4, 8) để thấy tác động khi số thread vượt số core.
- [ ] TV2, TV3: điền `cpu_scale`, `io_scale`, `pool_size` từ số đo hệ thống thật (phần A, `bench/`); trước khi có số đo, giữ bằng 1.0 và ghi rõ trong báo cáo.
- [ ] TV4: chốt mức factor và số lần lặp của `runtime_compare.json` trước khi chạy thí nghiệm chính.

## Nguồn

1. Apache Tomcat, HTTP Connector configuration (`maxThreads`, `maxConnections`, `acceptCount`): https://tomcat.apache.org/tomcat-10.1-doc/config/http.html
2. HikariCP, Configuration (`maximumPoolSize`, `connectionTimeout`): https://github.com/brettwooldridge/HikariCP
3. JEP 444: Virtual Threads: https://openjdk.org/jeps/444
4. JEP 491: Synchronize Virtual Threads without Pinning: https://openjdk.org/jeps/491
5. libuv, Thread pool work scheduling: https://docs.libuv.org/en/v1.x/threadpool.html ; Node.js, Don't Block the Event Loop: https://nodejs.org/en/learn/asynchronous-work/dont-block-the-event-loop
6. Node.js, Cluster (How it works): https://nodejs.org/api/cluster.html
7. Python, `concurrent.futures.ThreadPoolExecutor` (`max_workers` mặc định `min(32, os.cpu_count() + 4)`): https://docs.python.org/3/library/concurrent.futures.html ; asyncio, `loop.run_in_executor`: https://docs.python.org/3/library/asyncio-eventloop.html
8. Bun, Workers: https://bun.sh/docs/api/workers
9. Python support for free threading: https://docs.python.org/3/howto/free-threading-python.html
10. Python, `http.server.ThreadingHTTPServer` và `socketserver.ThreadingMixIn` (mỗi request một thread): https://docs.python.org/3/library/http.server.html ; https://docs.python.org/3/library/socketserver.html
