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
| `cpu` | `cpu_cv2 = 1`: Exp(trung bình `cpu_mean`). `cpu_cv2 > 1`: hyperexponential H2 cân bằng trung bình, cùng trung bình `cpu_mean`, hệ số biến thiên bình phương `cpu_cv2` | thời gian CPU; phần `post_frac` chạy sau I/O (callback hoàn tất, serialize response) |
| `io` | Exp(trung bình `io_mean`) | thời gian chờ I/O |
| `io_kind` | `fs` với xác suất `p_fs`; còn lại `db` với xác suất `p_db`, ngược lại `http` | `db`: truy vấn DB qua pool kết nối; `http`: gọi dịch vụ khác; `fs`: file, crypto |

H2 cân bằng (`cpu_cv2` = c² > 1): r = √((c² − 1)/(c² + 1)), p₁ = (1 + r)/2, p₂ = 1 − p₁; với xác suất p₁ lấy Exp trung bình m₁ = `cpu_mean`/(2p₁), với xác suất p₂ lấy Exp trung bình m₂ = `cpu_mean`/(2p₂). Kiểm tra: E[S] = `cpu_mean`, E[S²] = (1 + c²)·`cpu_mean`² (có test). Chọn nhánh bằng luồng ngẫu nhiên riêng `cpu_branch` (1 số mỗi lời gọi), rồi luồng `cpu` vẫn rút đúng 1 số; luồng `cpu_branch` chỉ được tạo khi `cpu_cv2 > 1`, nên `cpu_cv2 = 1` giống hệt trước đây và CRN giữa các mức `cpu_cv2` được giữ. Giá trị `cpu_cv2` không có số đo: là mức quét. Ví dụ c² = 10: khoảng 5% request nặng, trung bình khoảng 10,5 ms (dài hơn lát 2,25 ms và 5 ms). Với CPU Exp(1 ms) hầu như không request nào dài hơn lát, nên chia thời gian gần như không đổi gì; chỉ khi `cpu_cv2 > 1` khác biệt giữa chia thời gian và chạy tới khi xong mới lộ ra.

## Sơ đồ hàng đợi từng runtime

```
EVENT LOOP
asyncio, node  (1 process, 1 event loop)
  REQ --> [event loop: 1 server, FIFO, chạy tới khi xong] cpu_pre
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
            CPU [py_nogil: c = cores, RR 2,25 ms | py_gil: GIL, 1 server, RR 5 ms] (+ spawn_cost ở lượt CPU đầu nếu mỗi
            request một thread) -> I/O (thread bị chặn, không giữ GIL) -> CPU [như trước]
            RR = round-robin lượng tử `quantum`, chỉ khi bật (quantum = None là FIFO); bật trong runtime_compare_v2.json

spring  (Spring MVC + Tomcat, tắt virtual thread)
  REQ --K--> [Tomcat threads: c = threads] --giữ thread suốt request-->
               CPU [cores, RR 2,25 ms nếu bật quantum] -> I/O -> CPU [cores, RR] -> trả lời
               I/O db  : [Hikari: c = db_pool, chờ tối đa db_timeout -> lỗi], giữ kết nối io ms
               I/O http, fs: thread bị chặn io ms

MULTI VIRTUAL THREAD
loom  (Spring + virtual thread)
  REQ --K--> mỗi request một virtual thread (không giới hạn)
               CPU [carrier: c = cores, FIFO, không chia thời gian (JEP 444)] -> I/O (KHÔNG giữ carrier) -> CPU [carrier]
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
| `quantum` | py_gil | ms | None (FIFO); v2: 5.0 | None hoặc > 0 | GIL nhả theo `sys.getswitchinterval()`, mặc định 5 ms [11]: What's New In Python 3.2 ("It currently defaults to 5 milliseconds"); CPython `Python/ceval_gil.c`, `#define DEFAULT_INTERVAL 5000` (micro giây), kiểm tra ở tag v3.12.3 và v3.13.0 |
| `quantum` | py_nogil, spring | ms | None (FIFO); v2: 2.25 | None hoặc > 0 | lát thời gian mặc định của scheduler EEVDF của Linux: base slice 0,75 ms × (1 + ilog2(min(số core, 8))) = 2,25 ms với 4 core, `kernel/sched/fair.c` v6.6 và v6.12 [12]. Từ v6.18 giá trị gốc là 0,70 ms (2,1 ms với 4 core); chỉnh được bằng debugfs `sched/base_slice_ns` |
| `quantum` | loom, node, asyncio, node_cluster, bun, mq | – | không có tham số | – | loom: JEP 444 "The scheduler does not currently implement time sharing for virtual threads" [3]; Node.js: callback chạy tới khi xong [5]; truyền vào thì `TypeError` (bun: `ValueError`) |
| `spawn_cost` | py_nogil, py_gil (chỉ `mode="blocking"`, `threads=None`) | ms CPU mỗi request | 0.0; `py_thread_cost.json`: 0, 0.05, 0.2 | ≥ 0; > 0 chỉ khi `threads=None` | KHÔNG có số đo: mức quét. Căn cứ định tính: `ThreadingHTTPServer` mỗi request một thread [10]; JEP 444: "Platform threads, by contrast, are heavyweight and expensive, and thus often must be pooled" [3]. Cộng vào lượt CPU đầu, không nhân `cpu_scale` |
| `cpu_cv2` | workload (client, mọi runtime) | không thứ nguyên | 1.0 (Exp); v2: factor 1 và 10 | ≥ 1 | KHÔNG có số đo: mức quét. 1 = Exp như trước, > 1 = H2 cân bằng (xem "Workload chung") |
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
2. CPU của kernel thread là trạm `cores` server, round-robin lượng tử `quantum` trên MỘT hàng chung (chạy tối đa `quantum` ms rồi xếp cuối hàng; không ai chờ thì chạy tiếp). Đây là xấp xỉ của Linux EEVDF: Linux thật có runqueue riêng mỗi core, chọn task có virtual deadline sớm nhất (gần processor sharing có trọng số), và task vừa thức dậy sau I/O có thể được ưu tiên; mô hình có thể đánh giá thấp lợi ích của kernel thread cho phần `cpu_post`. Khi quantum → 0 RR tiến tới processor sharing (PS). Với phục vụ mũ trung bình không đổi, mọi kỷ luật bảo toàn công việc không dùng cỡ job (FIFO, RR, PS) có cùng L, W, U; khác biệt trung bình chỉ xuất hiện khi `cpu_cv2 > 1` và có request dài hơn lát (tách `cpu_pre`/`cpu_post` làm hỗn hợp có c² ≈ 1,7 nên ngay với `cpu_cv2 = 1` vẫn có thể có khác biệt nhỏ). `quantum = None` là FIFO như trước (mặc định của lớp và của registry); bật bằng file cấu hình. Thống kê `Lq_cpu` với RR tính cả thread bị preempt đang chờ lượt tiếp (số thread runnable đang chờ CPU). Loom và event loop không chia thời gian (xem giả định 3 và 6).
3. Scheduler của virtual thread là ForkJoinPool chạy chế độ FIFO, số carrier mặc định bằng số processor; khi virtual thread chờ I/O mạng nó unmount và carrier rảnh [3].
4. Pinning: virtual thread chạy trong khối `synchronized` mà bị chặn thì giữ carrier (JDK 21) [3]; JDK 24 bỏ việc này [4]. Tỉ lệ request bị pin là tham số `p_pin`.
5. File I/O của virtual thread: JDK bù bằng cách tạm tăng số carrier, nên mô hình coi như không giữ carrier [3].
6. Node.js và Python asyncio chạy code ứng dụng trên một event loop (1 server); Node.js đẩy fs, `dns.lookup`, crypto, zlib sang libuv thread pool [5], asyncio đẩy việc chặn sang default executor qua `run_in_executor` / `to_thread` [7]; I/O mạng không dùng thread pool.
7. Bun được xếp vào multi kernel thread theo cách phân loại của thầy: ứng dụng chạy `threads` Worker, mỗi Worker là một kernel thread có event loop riêng [8], các thread chia chung `cores` core và một thread pool I/O file. Với `threads=1` mô hình trùng Node.js 1 process (có test). Mọi khác biệt về tốc độ của Bun so với Node.js là tham số `cpu_scale`, `io_scale`.
8. GIL được mô hình là trạm 1 server cho phần CPU, round-robin lượng tử 5 ms (`sys.getswitchinterval()` [11]) khi bật `quantum`; thread đang chờ I/O nhả GIL. Khác thật: thread nào nhận GIL tiếp do hệ điều hành quyết định (mô hình xếp cuối hàng), và có hiện tượng convoy (thread I/O phải đợi hết switchinterval mới có GIL). Như giả định 2, thời gian đáp ứng trung bình không đổi khi phục vụ mũ. Bản free-threaded không có GIL (đúng như `py_nogil`).
9. Chi phí tạo thread (`spawn_cost`) là một lượng CPU cố định ở đầu request trên trạm CPU (GIL với `py_gil`, core với `py_nogil`), không nhân `cpu_scale`, chưa có số đo (xấp xỉ: thật ra thread chính gọi `Thread.start()`, và còn chi phí bộ nhớ stack, huỷ thread). Thread pool (`threads=N`, Tomcat) dùng lại thread nên không có chi phí này; virtual thread rẻ [3] nên giữ 0.
10. Không mô hình: chi phí chuyển ngữ cảnh (cỡ micro giây so với lát cỡ mili giây; ảnh hưởng nhỏ hơn 0,1% thời gian CPU với CPU 1 ms, không có số đo chính thức nên thêm tham số chỉ là mức quét không căn cứ), chi phí tạo thread có số đo (#23), giới hạn số thread của hệ điều hành (`ulimit -u`, `threads-max`, bộ nhớ: hàng chục nghìn thread trở lên, ngoài tầm tải của ma trận nên tham số sẽ không đổi kết quả nào). Bun chưa chia thời gian khi số Worker vượt số core.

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
| py_nogil, py_gil, spring | `quantum = None` hoặc 1e9 (lớn hơn mọi nhu cầu) | giống hệt không truyền, cùng seed (kể cả `events`) |
| node, loom | `cpu_cv2 = 1` | giống hệt không truyền, cùng seed |
| (client) | `cpu_cv2 = 4`, 200000 mẫu | trung bình 1 (±2%), c² = 4 (±5%) |
| node | I/O = 0, `cpu_cv2 = 4` | M/G/1 FCFS Pollaczek-Khinchine: W = E[S] + λE[S²]/(2(1 − ρ)) |
| py_gil | I/O = 0, `cpu_cv2 = 4`, `quantum = 0,1` | M/G/1-PS: W = E[S]/(1 − ρ), U = ρ; và W nhỏ hơn FIFO cùng seed ít nhất 0,5 ms |
| py_nogil | mỗi request một thread, 2 core, I/O = 0, `quantum = 0,25`, CPU Exp | M/M/2 (RR không đổi trung bình khi phục vụ mũ) |
| py_gil | I/O = 0, `cpu_cv2 = 4`, `quantum = 0,3` so với FIFO | `u_cpu` bằng nhau (bảo toàn công việc), `latency_mean` khác nhau |
| spring | `cores=None`, `quantum = 0,1` | giống hệt không truyền (trạm CPU vô hạn) |
| py_nogil, py_gil | `spawn_cost = 0` | giống hệt không truyền, cùng seed |
| py_gil | I/O = 0, `spawn_cost = 0,2`, CPU Exp | M/G/1 với phục vụ S + s: E[S+s] = E[S] + s, E[(S+s)²] = E[S²] + 2sE[S] + s²; U = λ(E[S] + s) |
| py_nogil, py_gil, bun, spring, loom, node | `quantum`, `spawn_cost`, `cpu_cv2` sai | `ValueError` (giá trị ≤ 0, `spawn_cost > 0` với `threads=N`, bun) hoặc `TypeError` (runtime không có tham số) |

## Lệnh

```
python manage.py runtime --runtime main --lam 0.9 --reps 3     # 5 hệ thống chính (mặc định đọc runtime_compare_v2.json)
python manage.py runtime --runtime all --lam 0.9 --reps 3      # thêm 3 mốc so sánh
python manage.py runtime --runtime all --lam 0.9 --cpu-cv2 10 --io-mean 200   # CPU biến thiên mạnh, I/O dài
python manage.py runtime --runtime loom --lam 2 --launcher runner
python manage.py runtime --config experiments/configs/runtime_compare.json   # v1: không chia thời gian (tham chiếu)
python manage.py matrix experiments/configs/runtime_compare_v2.json          # 960 lần chạy
python manage.py matrix experiments/configs/spring_threads.json              # 90 lần: spring x threads x io_mean x lam
python manage.py matrix experiments/configs/loom_pinning.json                # 120 lần: loom x p_pin x jdk x io_mean x lam
python manage.py matrix experiments/configs/py_thread_cost.json              # 120 lần: py_* x spawn_cost x lam
```

## Việc còn lại

- [ ] TV2, TV3: vẽ sơ đồ hàng đợi trên thành hình cho báo cáo Phase 1.
- [ ] TV2: chạy `loom_pinning.json` (quét `p_pin` và `jdk`) và `spring_threads.json` (quét `threads`) để thấy khi nào thread pool là nút cổ chai (spring 200, py_* với pool 8: với I/O 50 ms, 8 thread chỉ chịu được khoảng 0,16 request/ms). Runner truyền factor tham số runtime cho mọi runtime trong file, nên các quét riêng một runtime nằm trong file cấu hình chỉ chứa runtime đó.
- [ ] TV2: chạy `py_thread_cost.json` (quét `spawn_cost`); số đo chi phí tạo thread thật để `bench/` (vấn đề #23).
- [ ] TV3: quét `threads` của bun (1, 2, 4, 8) để thấy tác động khi số thread vượt số core.
- [ ] TV2, TV3: điền `cpu_scale`, `io_scale`, `pool_size` từ số đo hệ thống thật (phần A, `bench/`); trước khi có số đo, giữ bằng 1.0 và ghi rõ trong báo cáo.
- [x] TV4: chốt mức factor và số lần lặp của `runtime_compare_v2.json` (và ba file nhỏ) trước khi chạy thí nghiệm chính; `runtime_compare.json` (v1) giữ làm tham chiếu không chia thời gian. Đã chạy v2 (960 lần) trên `1b7a9f6` ngày 23/11 và chạy lại trên `c5172e8` ngày 25/11 (sau khi sửa B11): hai lần trùng khớp từng ô.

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
11. Python, `sys.setswitchinterval` ("the ideal duration of the timeslices allocated to concurrently running Python threads"): https://docs.python.org/3/library/sys.html#sys.setswitchinterval ; What's New In Python 3.2 (GIL mới, mặc định 5 ms): https://docs.python.org/3/whatsnew/3.2.html ; CPython `Python/ceval_gil.c` (`DEFAULT_INTERVAL 5000`): https://github.com/python/cpython/blob/v3.12.3/Python/ceval_gil.c#L215
12. Linux, `kernel/sched/fair.c` (`sysctl_sched_base_slice`, `get_update_sysctl_factor`): https://github.com/torvalds/linux/blob/v6.12/kernel/sched/fair.c ; tài liệu khái niệm EEVDF (không ghi con số mặc định): https://docs.kernel.org/scheduler/sched-eevdf.html
13. Node.js, Don't Block the Event Loop: "While a thread is blocked working on behalf of one client, it cannot handle requests from any other clients": https://nodejs.org/en/learn/asynchronous-work/dont-block-the-event-loop (cũng là [5])
