# spe-btl – BTL Đánh giá hiệu năng hệ thống (CO3007, HK261)

Repo chung của nhóm 4 người. Kế hoạch chi tiết: file "Kế hoạch phân công nhóm dev 4 người – BTL SPE" (bản chính trên Claude Docs).

## Đề bài

Đề hk261: dùng event simulator (bộ mô phỏng **bkitevsim** của thầy) để mô phỏng **hệ thống có giao tiếp bất đồng bộ / hoạt động bất đồng bộ**, rồi đo đạc, đánh giá và báo cáo. Theo thầy có ba cách tiếp cận bất đồng bộ; nhóm chọn 5 hệ thống chính (Python được xét ở hai chế độ):

| Cách tiếp cận | Hệ thống chính | Mốc so sánh | Mô hình DES trong repo |
|---|---|---|---|
| Event loop | Python asyncio, Node.js | Node.js cluster | `models/runtimes/event_loop.py` |
| Multi kernel thread | Bun (nhiều Worker), Python 3.13t bỏ GIL | Python có GIL, Spring tắt virtual thread | `models/runtimes/kernel_thread.py` |
| Multi virtual thread | Spring + Loom | Spring tắt virtual thread | `models/runtimes/virtual_thread.py` |

Bài gồm **hai phần tách biệt**:
- **Phần A, hệ thống thật:** chạy cùng một dịch vụ nhỏ trên asyncio, Node.js, Bun, Python 3.13t và Spring Loom, sinh tải và đo (`bench/`).
- **Phần B, mô phỏng DES:** mô hình hàng đợi của các hệ thống đó chạy trên bkitevsim (`sim/`, `models/`, `scenarios/`). Trước khi mô hình các hệ thống, công cụ DES được kiểm chứng bằng 6 mô hình một hàng đợi của mục 2.1 và mạng Jackson so với công thức giải tích. Bộ mô phỏng viết bằng asyncio chỉ là cách hiện thực, không phải đối tượng được so sánh.

Số đo phần A dùng để hiệu chỉnh tham số (`cpu_scale`, `io_scale`, ...) và để đối chiếu (validation) với kết quả phần B.

Yêu cầu lấy từ đề `hk261_BKsyspeEvsim.pdf` (mục 2, 4, 5.1, 6) và thông báo của thầy; bảng truy vết ở `docs/00-yeu-cau-de.md`.

**Bài nộp:**
- Phase 1: `Spe-Ass-Spec-<GroupName>.pdf` (đặc tả, metric, factor và tham số) kèm mã nguồn.
- Phần develop: một file **PDF báo cáo kết quả thực thi và đánh giá đo đạc**, cùng **mã nguồn dạng `.zip`** (tên theo đề: `Spe-Ass-final-<GroupName>.zip`). PDF bao đủ mục 6.2 của đề: sơ đồ kiến trúc và lớp, workload, thí nghiệm, validation và đánh giá, user manual.
- Phase 3: chấm chéo verification, kết quả test, dữ liệu validation.

**Bài so sánh bên ngoài** (repo Java VT, Node.js, Bun trong folder `java-virtual-thread-nodejs-bun-comparision`): **chỉ để đọc**, đăng link lên diễn đàn, **không làm report** về bài này và không lấy số liệu của họ làm kết quả của nhóm. Ghi chú đọc ở `docs/02-doc-bai-so-sanh.md`.

## Cài đặt

1. Cần Python ≥ 3.11 (`asyncio.TaskGroup`, `asyncio.Runner`). Nên dùng 3.13. Không cần cài thêm thư viện nào.
2. Đặt folder này **cạnh** folder bộ mô phỏng của thầy:
   ```
   D:\Subject\dghn\
     hk261_spe_BKsyspeEvsim (1)\hk261_spe_BKsyspeEvsim\bkitevsim\...
     spe-btl\                     <- repo này
   ```
   Cách đặt một cấp `hk261_spe_BKsyspeEvsim\bkitevsim\...` cạnh `spe-btl\` cũng được tự nhận. Nếu để chỗ khác, đặt biến môi trường `BKITEVSIM_PATH` trỏ tới thư mục chứa folder `bkitevsim`. **Không chép mã nguồn bkitevsim vào repo** (giấy phép chỉ cho dùng để học CO3007) và **không sửa thẳng code gốc của thầy**; nếu cần vá thì đặt trong `sim/patches/` (thầy đã cho phép sửa lỗi bộ mô phỏng, xem `sim/BUGS.md`). Chỉ vá khi code gốc làm kết quả mô phỏng sai mà không né được; mọi vấn đề khác giải quyết bằng kiến trúc của nhóm.
3. Kiểm tra:
   ```
   cd D:\Subject\dghn\spe-btl
   python manage.py check
   python manage.py test
   ```

## Lệnh chính

`manage.py` thay cho Makefile (chạy được trên Windows). Lệnh tương đương `make verify` trong kế hoạch là `python manage.py test` (toàn bộ test) hoặc `python manage.py verify` (bản nhanh hơn).

| Lệnh | Việc |
|---|---|
| `python manage.py samples` | Chạy 3 demo gốc của thầy. **Cả nhóm chạy và đọc trace trước** |
| `python manage.py test` | **Toàn bộ test** (verification + validation) bằng một lệnh |
| `python manage.py verify` | Test lớp non-blocking, lỗi bkitevsim, mô hình runtime (bỏ validation 6 hàng đợi và mạng) |
| `python manage.py runtime --runtime main --lam 0.9` | Client open-loop + mô hình 5 hệ thống chính: asyncio, node, bun, py_nogil, loom (`--runtime all` thêm 3 mốc: node_cluster, py_gil, spring). Workload và tham số runtime mặc định lấy từ `experiments/configs/runtime_compare_v2.json` (bật chia thời gian của kernel thread; `--config experiments/configs/runtime_compare.json` là v1 không chia thời gian); cờ dòng lệnh ghi đè (kể cả `--cpu-cv2`); `--config none` dùng mặc định của `registry.py` |
| `python manage.py queue --model mmck --lam 3 --mu 1 --c 4 --K 8` | 6 mô hình hàng đợi so với giải tích (kiểm chứng công cụ DES) |
| `python manage.py network` | Mạng Jackson so với giải tích |
| `python manage.py channel --lam 0.4 --K 3` | Blocking vs non-blocking |
| `python manage.py fanout --n 3 --p-loss 0.05 --timeout 8` | So sánh `future` / `gather` / `as_completed` / `taskgroup` |
| `python manage.py matrix experiments/configs/<x>.json` | Chạy ma trận thí nghiệm, ghi CSV và `.meta.json` vào `results/raw/` |
| `python manage.py gil <config> --pythons "py -3.13" "py -3.13t"` | So sánh GIL / không GIL |
| `python manage.py summarize <csv> --by <cột>` | Bảng trung bình ± KTC 95% |

## Cấu trúc và phân công

Theo bảng vai trò của kế hoạch (review chéo: TV1 duyệt TV2, TV2 duyệt TV3, TV3 duyệt TV4, TV4 duyệt TV1):

```
spe-btl/
  manage.py          điểm chạy chung
  common/            nạp bkitevsim, luồng ngẫu nhiên CRN, thống kê, ghi kết quả   (cả nhóm)
  sim/               TV1: lớp non-blocking (nbloop.py), launch.py (asyncio.run / Runner / custom loop),
                          sổ lỗi bkitevsim (BUGS.md), patches/
  models/
    queues/          TV1: 6 mô hình một hàng đợi + công thức giải tích
    network/         TV2: mạng hàng đợi Jackson
    runtimes/        mô hình DES: TV3 event loop (asyncio, Node.js) + Bun;  TV2 Loom, Spring, Python bỏ GIL / có GIL;
                     TV1 hàng đợi tin nhắn
  scenarios/         TV3: client open-loop (loadgen.py), kênh blocking/non-blocking, fan-out
  bench/             phần A: dịch vụ mẫu và cách đo hệ thống thật (TV2, TV3 chạy; TV4 chốt quy trình đo)
  experiments/       TV4 thiết kế, TV2/TV3 chạy: cấu hình thí nghiệm, bộ seed, GIL / không GIL
  results/raw/       log thô do script tạo, KHÔNG sửa tay
  analysis/          TV4: định nghĩa metric, tổng hợp KTC 95%, hình
  report/            TV4: LaTeX cho báo cáo PDF, user manual
  docs/              TV4: truy vết yêu cầu đề, quy trình nhóm, ghi chú đọc bài so sánh
  tests/             TV1: verification + validation (manage.py test)
```

Mỗi folder có `README.md` gồm: những gì đã có, checklist việc cần làm, và định nghĩa hoàn thành. Bắt đầu từ:
- `docs/05-lo-trinh-doc-repo.md`: **lộ trình đọc repo**, file nào đọc trước, đọc để làm gì (cấu trúc, mã nguồn, chạy, tham số, log, so sánh).
- `docs/04-danh-sach-van-de.md`: **sổ theo dõi vấn đề** (đã sửa, chưa sửa, ghi nhận); phát hiện hay sửa vấn đề nào thì cập nhật vào đây.
- `docs/03-huong-dan-doc-code.md`: **hướng dẫn đọc code, chạy mô phỏng và đọc metric** (luồng một request, các bẫy khi đọc kết quả, bài tập tự kiểm tra).
- `docs/00-yeu-cau-de.md`: bảng yêu cầu đề → code → người phụ trách → trạng thái.
- `docs/01-quy-trinh-nhom.md`: nhánh, review, quy tắc dùng AI.
- `sim/BUGS.md`: các lỗi của bkitevsim gốc mà ai cũng phải biết trước khi code.
- `models/runtimes/README.md`: sơ đồ hàng đợi, tham số và nguồn của 5 hệ thống chính và 3 mốc so sánh.

## Ba điều không được làm

1. Dùng thời gian thật để điều khiển mô phỏng: `asyncio.sleep(giây thật)`, `asyncio.wait_for`, `time.time()` trong logic.
2. Để `bucket_width` mặc định cho mô phỏng dài. Luôn dùng `bk.safe_bucket_width(horizon)` (lỗi B1); `NBEventLoop` đã làm việc này.
3. Sửa tay hoặc xoá file trong `results/raw/`. Mọi con số trong báo cáo phải truy về một file log thô ở đó.

## Trạng thái hiện tại

- Mô hình DES đã chia theo ba cách tiếp cận của thầy: `event_loop.py` (asyncio, Node.js, cluster), `kernel_thread.py` (Bun nhiều Worker, Python bỏ GIL / có GIL, Spring tắt virtual thread), `virtual_thread.py` (Spring Loom). Toàn bộ `python manage.py test` đạt 66/66 (gồm 12 test mới của #9) trên Python 3.12.3 có GIL (Linux) ngày 22/11 (khoảng 110 giây); chưa chạy trên bản free-threaded.
- Đã có: 6 mô hình một hàng đợi (kiểm chứng công cụ DES), mạng Jackson, lớp non-blocking, mô hình 5 hệ thống chính và 3 mốc so sánh, client open-loop chạy được bằng `asyncio.run`, `asyncio.Runner` và custom event loop với kết quả giống hệt nhau, cấu hình `experiments/configs/runtime_compare.json` (v1, không chia thời gian).
- Vấn đề #9 (các mô hình trùng nhau từng chữ số): đã thêm chia thời gian `quantum` cho kernel thread, `spawn_cost`, factor `cpu_cv2`, cấu hình `runtime_compare_v2.json` và ba ma trận nhỏ `spring_threads.json`, `loom_pinning.json`, `py_thread_cost.json`. **Chưa chạy ma trận nào của v2.**
- **Chưa chạy lại `runtime_compare.json` với cấu hình hiện tại.** Hai lần chạy trước trong `results/raw/` đã bị loại, lý do ở `results/EXCLUDED.md`.
- Còn thiếu: toàn bộ phần A (`bench/`, mới có quy trình), tài liệu 10 bước cho Phase 1, sơ đồ hàng đợi dạng hình, hiệu chỉnh `cpu_scale` / `io_scale` từ số đo thật, phân tích và báo cáo PDF. Chi tiết trong từng `README.md`.
