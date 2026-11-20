# models/runtimes – Mô hình hàng đợi của Node.js, Bun, Spring và Spring Loom

**Người phụ trách:** TV2 (thread based: Spring, Loom), TV3 (function based: Node.js, cluster, Bun), TV1 (data based).
**Review chéo (theo bảng vai trò của kế hoạch):** TV1 duyệt phần của TV2, TV2 duyệt phần của TV3, TV4 duyệt phần của TV1.

Đề hk261 là đề asynchronous: nhóm dùng asyncio trên bkitevsim để mô phỏng mô hình hàng đợi của Node.js, Bun và Java Spring Loom, rồi đo đạc, đánh giá và báo cáo. Folder này chứa các mô hình đó. Mỗi mô hình là một LP non-blocking (`sim.nbloop.NBProcess`) chạy trên `NBEventLoop`; event queue của loop dùng `bk.safe_bucket_width(horizon)` để né lỗi B1. Client sinh tải nằm ở `scenarios/loadgen.py`.

Đơn vị thời gian là **mili giây**; λ tính bằng request/ms.

## Ba cách hiện thực bất đồng bộ và file tương ứng

| Cách hiện thực | File | Runtime (tên trong registry) |
|---|---|---|
| Thread based | `thread_based.py` | `spring` (tắt virtual thread), `loom` (bật virtual thread, có biến thể pinning) |
| Function based | `function_based.py` | `node` (1 process), `node_cluster` (N worker), `bun` |
| Data based | `data_based.py` | `mq` (hàng đợi tin nhắn M/M/c/K) |
| Lớp chung | `base.py`, `registry.py` | nhận REQ, kiểm tra sức chứa K, thống kê; bảng tên runtime |

## Workload chung

Client lấy mẫu nhu cầu tài nguyên của từng request (cùng seed thì cùng workload cho mọi runtime):

| Nhu cầu | Phân phối | Ý nghĩa |
|---|---|---|
| `cpu` | Exp(trung bình `cpu_mean`) | thời gian CPU; phần `post_frac` chạy sau I/O (callback hoàn tất, serialize response) |
| `io` | Exp(trung bình `io_mean`) | thời gian chờ I/O |
| `io_kind` | `fs` với xác suất `p_fs`; còn lại `db` với xác suất `p_db`, ngược lại `http` | `db`: truy vấn DB qua pool kết nối; `http`: gọi dịch vụ khác; `fs`: file, crypto |

## Sơ đồ hàng đợi từng runtime

```
spring  (Spring MVC + Tomcat, tắt virtual thread)
  REQ --K--> [Tomcat threads: c = threads] --giữ thread suốt request-->
               CPU [cores, FIFO] -> I/O -> CPU [cores, FIFO] -> trả lời
               I/O db  : [Hikari: c = db_pool, chờ tối đa db_timeout -> lỗi], giữ kết nối io ms
               I/O http, fs: thread bị chặn io ms

loom  (Spring + virtual thread)
  REQ --K--> mỗi request một virtual thread (không giới hạn)
               CPU [carrier: c = cores, FIFO] -> I/O (KHÔNG giữ carrier) -> CPU [carrier]
               I/O db  : [Hikari: c = db_pool]; http, fs: trạm trễ
               pinning (xác suất p_pin, chỉ khi jdk < 24): giữ carrier từ đầu tới cuối, kể cả lúc chờ I/O

node  (Node.js 1 process)
  REQ --> [event loop: 1 server, FIFO] cpu_pre
            -> I/O db, http: trạm trễ M/M/inf (io_pool=N nếu muốn giới hạn như pool của driver)
            -> I/O fs: [libuv thread pool: c = pool_size = 4]
          --> [event loop: 1 server, FIFO] cpu_post -> trả lời

node_cluster  (N worker, mỗi worker là một bản "node" ở trên, có event loop và libuv pool riêng)
  REQ --dispatch rr | random--> worker i

bun   cùng sơ đồ với node; khác biệt chỉ qua tham số cpu_scale, io_scale, pool_size

mq    (data based)
  REQ --K--> [buffer FIFO, giữ thứ tự đến] --> [c = consumers] xử lý cpu + io -> trả lời
```

## Bảng tham số

| Tham số | Runtime | Đơn vị | Mặc định | Miền giá trị | Lý do / nguồn |
|---|---|---|---|---|---|
| `threads` | spring | thread | 200 | ≥ 1 | Tomcat `maxThreads` mặc định 200 [1] |
| `K` | spring, loom | request | 8192 + 100 | ≥ threads hoặc None | Tomcat NIO `maxConnections` 8192 + `acceptCount` 100 [1] |
| `cores` | spring, loom, node_cluster | core | 4 | ≥ 1 hoặc None (vô hạn) | máy giả định 4 core; với loom là số carrier (mặc định của scheduler bằng số processor) [3] |
| `db_pool` | spring, loom | kết nối | 50 | ≥ 1 hoặc None | HikariCP mặc định 10 [2]; nhóm lấy 50 theo `src/main/resources/application.yml` của repo so sánh (`maximum-pool-size: 50`) |
| `db_timeout` | spring, loom | ms | 30000 | > 0 hoặc None | HikariCP `connectionTimeout` mặc định 30000 ms [2] |
| `p_pin` | loom | xác suất | 0 | [0, 1] | không có số đo nên để là tham số và quét; pinning do `synchronized` [3] |
| `jdk` | loom | phiên bản | 21 | 21, 24, ... | từ JDK 24 `synchronized` không còn ghim carrier [4] |
| `pool_size` | node, node_cluster, bun | thread | 4 | ≥ 1 | libuv thread pool mặc định 4, đổi bằng `UV_THREADPOOL_SIZE` [5] |
| `io_pool` | node, node_cluster, bun | kết nối | None | ≥ 1 hoặc None | theo kế hoạch, I/O mạng của Node.js là trạm trễ; đặt N để mô phỏng pool của driver DB |
| `workers` | node_cluster | process | 4 | 1 .. cores | mỗi worker một core; cluster nhiều worker hơn core chưa được mô hình hoá |
| `dispatch` | node_cluster | – | `rr` | `rr`, `random` | primary chia round-robin trên mọi nền tảng trừ Windows [6] |
| `cpu_scale`, `io_scale` | bun (và node) | hệ số | 1.0 | > 0 | khác biệt của Bun so với Node.js; chỉ điền khi có số đo, không đoán |
| `consumers` | mq | consumer | 1 | 1 .. K | số tiến trình lấy tin ra xử lý |

## Giả định (mỗi giả định có nguồn hoặc được đưa thành tham số)

1. Platform thread của Spring bị **giữ** trong suốt request, kể cả lúc chờ I/O (mô hình thread-per-request của Tomcat) [1].
2. CPU của các thread được mô hình là trạm FIFO `cores` server. Hệ điều hành thật chia thời gian (processor sharing); với thời gian phục vụ mũ, M/M/1 FIFO và PS có cùng thời gian đáp ứng trung bình, còn với nhiều core đây là xấp xỉ. Cần ghi điều này vào báo cáo.
3. Scheduler của virtual thread là ForkJoinPool chạy chế độ FIFO, số carrier mặc định bằng số processor; khi virtual thread chờ I/O mạng nó unmount và carrier rảnh [3].
4. Pinning: virtual thread chạy trong khối `synchronized` mà bị chặn thì giữ carrier (JDK 21) [3]; JDK 24 bỏ việc này [4]. Tỉ lệ request bị pin là tham số `p_pin`.
5. File I/O của virtual thread: JDK bù bằng cách tạm tăng số carrier, nên mô hình coi như không giữ carrier [3].
6. Node.js chạy callback JavaScript trên một event loop (1 server); fs, `dns.lookup`, crypto và zlib chạy trên libuv thread pool; I/O mạng không dùng thread pool [5].
7. Bun: nhóm không tự đoán cơ chế bên trong; Bun dùng cùng sơ đồ với Node.js, mọi khác biệt là tham số (`cpu_scale`, `io_scale`, `pool_size`). Với tham số mặc định, Bun cho kết quả giống hệt Node.js (có test).

## Ca suy biến dùng để validation (`tests/test_runtimes.py`)

| Runtime | Cấu hình | Phải khớp |
|---|---|---|
| node | I/O = 0 | M/M/1 (W, U, L) |
| node | CPU = 0, mọi I/O là fs | M/M/4 trên libuv pool |
| node | CPU = 0, I/O mạng | M/M/∞: W = E[io] |
| node_cluster | 2 worker, `dispatch=random`, I/O = 0 | 2 hàng M/M/1 độc lập, mỗi hàng λ/2 |
| bun | tham số mặc định | giống hệt node, cùng seed |
| bun | `cpu_scale = 0.5`, I/O = 0 | M/M/1 với µ = 2 |
| spring | `cores=None`, I/O = 0, K vô hạn | M/M/c với c = threads (W, U, Lq) |
| spring | như trên, K hữu hạn | M/M/c/K (P_block, L) |
| spring | pool DB 1 kết nối, `db_timeout` nhỏ | có lỗi do hết giờ chờ kết nối |
| loom | I/O = 0, không pin | M/M/c với c = cores |
| loom | CPU = 0, không pin | carrier không bận, W = E[io] |
| loom | CPU = 0, `p_pin = 1`, JDK 21 | M/M/c trên carrier, phục vụ = io |
| loom | `p_pin = 1`, JDK 24 | giống hệt không pin, cùng seed |
| mq | 1 consumer, K = 3, I/O = 0 | M/M/1/K (P_block, L, U) |

## Lệnh

```
python manage.py runtime --runtime all --lam 0.9 --reps 3
python manage.py runtime --runtime loom --lam 2 --launcher runner
python manage.py matrix experiments/configs/runtime_compare.json
```

## Việc còn lại

- [ ] TV2, TV3: vẽ sơ đồ hàng đợi trên thành hình cho báo cáo Phase 1.
- [ ] TV2: quét `p_pin` và `jdk` (biến thể pinning); quét `threads` để thấy khi nào Tomcat thread pool là nút cổ chai.
- [ ] TV3: điền `cpu_scale`, `io_scale`, `pool_size` của Bun chỉ khi có số đo (đo server thật là tuỳ chọn); nếu không, giữ bằng Node.js và ghi rõ trong báo cáo.
- [ ] TV4: chốt mức factor và số lần lặp của `runtime_compare.json` trước khi chạy thí nghiệm chính.

## Nguồn

1. Apache Tomcat, HTTP Connector configuration (`maxThreads`, `maxConnections`, `acceptCount`): https://tomcat.apache.org/tomcat-10.1-doc/config/http.html
2. HikariCP, Configuration (`maximumPoolSize`, `connectionTimeout`): https://github.com/brettwooldridge/HikariCP
3. JEP 444: Virtual Threads: https://openjdk.org/jeps/444
4. JEP 491: Synchronize Virtual Threads without Pinning: https://openjdk.org/jeps/491
5. libuv, Thread pool work scheduling: https://docs.libuv.org/en/v1.x/threadpool.html ; Node.js, Don't Block the Event Loop: https://nodejs.org/en/learn/asynchronous-work/dont-block-the-event-loop
6. Node.js, Cluster (How it works): https://nodejs.org/api/cluster.html
