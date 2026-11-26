# spe-btl – BTL Đánh giá hiệu năng hệ thống (CO3007, HK261)

## Đề bài

Đề hk261: dùng event simulator (bộ mô phỏng **bkitevsim** của thầy) để mô phỏng **hệ thống có giao tiếp bất đồng bộ / hoạt động bất đồng bộ**, rồi đo đạc, đánh giá và báo cáo. Theo thầy có ba cách tiếp cận bất đồng bộ; nhóm chọn 5 hệ thống chính (Python được xét ở hai chế độ):

| Cách tiếp cận | Hệ thống chính | Mốc so sánh | Mô hình DES trong repo |
|---|---|---|---|
| Event loop | Python asyncio, Node.js | Node.js cluster | `models/runtimes/event_loop.py` |
| Multi kernel thread | Bun (nhiều Worker), Python 3.13t bỏ GIL | Python có GIL, Spring tắt virtual thread | `models/runtimes/kernel_thread.py` |
| Multi virtual thread | Spring + Loom | Spring tắt virtual thread | `models/runtimes/virtual_thread.py` |

Bài gồm **hai phần tách biệt**:
- **Phần A, hệ thống thật:** chạy cùng một dịch vụ nhỏ trên asyncio, Node.js, Bun, Python 3.13t và Spring Loom, sinh tải và đo (chưa làm).
- **Phần B, mô phỏng DES:** mô hình hàng đợi của các hệ thống đó chạy trên bkitevsim (`sim/`, `models/`, `scenarios/`). Trước khi mô hình các hệ thống, công cụ DES được kiểm chứng bằng 6 mô hình một hàng đợi của mục 2.1 và mạng Jackson so với công thức giải tích. Bộ mô phỏng viết bằng asyncio chỉ là cách hiện thực, không phải đối tượng được so sánh.

Số đo phần A dùng để hiệu chỉnh tham số (`cpu_scale`, `io_scale`, ...) và để đối chiếu (validation) với kết quả phần B.

Yêu cầu lấy từ đề `hk261_BKsyspeEvsim.pdf` (mục 2, 4, 5.1, 6) và thông báo của thầy.

**Bài nộp:**
- Phase 1: `Spe-Ass-Spec-<GroupName>.pdf` (đặc tả, metric, factor và tham số) kèm mã nguồn.
- Phần develop: một file **PDF báo cáo kết quả thực thi và đánh giá đo đạc**, cùng **mã nguồn dạng `.zip`** (tên theo đề: `Spe-Ass-final-<GroupName>.zip`). PDF bao đủ mục 6.2 của đề: sơ đồ kiến trúc và lớp, workload, thí nghiệm, validation và đánh giá, user manual.
- Phase 3: chấm chéo verification, kết quả test, dữ liệu validation.

## Cài đặt

1. Cần Python ≥ 3.11 (`asyncio.TaskGroup`, `asyncio.Runner`). Nên dùng 3.13. Không cần cài thêm thư viện nào.
2. Đặt folder này **cạnh** folder bộ mô phỏng của thầy:
   ```
   D:\Subject\dghn\
     hk261_spe_BKsyspeEvsim (1)\hk261_spe_BKsyspeEvsim\bkitevsim\...
     spe-btl\                     <- repo này
   ```
   Cách đặt một cấp `hk261_spe_BKsyspeEvsim\bkitevsim\...` cạnh `spe-btl\` cũng được tự nhận. Nếu để chỗ khác, đặt biến môi trường `BKITEVSIM_PATH` trỏ tới thư mục chứa folder `bkitevsim`. **Không chép mã nguồn bkitevsim vào repo** (giấy phép chỉ cho dùng để học CO3007) và **không sửa thẳng code gốc của thầy**; các lỗi đã biết được xử lý bằng kế thừa và tham số an toàn (xem `sim/BUGS.md`).
3. Kiểm tra:
   ```
   cd D:\Subject\dghn\spe-btl
   python manage.py check
   python manage.py test
   ```

## Lệnh chính

`manage.py` thay cho Makefile (chạy được trên Windows).

| Lệnh | Việc |
|---|---|
| `python manage.py samples` | Chạy 3 demo gốc của thầy. **Cả nhóm chạy và đọc trace trước** |
| `python manage.py test` | **Toàn bộ test** (verification + validation) bằng một lệnh |
| `python manage.py verify` | Test lớp non-blocking, lỗi bkitevsim, mô hình runtime (bỏ validation 6 hàng đợi và mạng) |
| `python manage.py runtime --runtime main --lam 0.9` | Client open-loop + mô hình 5 hệ thống chính: asyncio, node, bun, py_nogil, loom (`--runtime all` thêm 3 mốc: node_cluster, py_gil, spring). Workload và tham số runtime mặc định lấy từ `experiments/configs/runtime_compare_v2.json` (bật chia thời gian của kernel thread); cờ dòng lệnh ghi đè (kể cả `--cpu-cv2`); `--config none` dùng mặc định của `registry.py` |
| `python manage.py queue --model mmck --lam 3 --mu 1 --c 4 --K 8` | 6 mô hình hàng đợi so với giải tích (kiểm chứng công cụ DES) |
| `python manage.py network` | Mạng Jackson so với giải tích |
| `python manage.py channel --lam 0.4 --K 3` | Blocking vs non-blocking |
| `python manage.py fanout --n 3 --p-loss 0.05 --timeout 8` | So sánh `future` / `gather` / `as_completed` / `taskgroup` |
| `python manage.py matrix experiments/configs/<x>.json` | Chạy ma trận thí nghiệm, ghi CSV và `.meta.json` vào `results/raw/` |
| `python manage.py gil <config> --pythons "py -3.13" "py -3.13t"` | So sánh GIL / không GIL |
| `python manage.py mechanisms callback\|pubsub\|stream` | Callback thuần, pub/sub, StreamReader/StreamWriter |
| `python manage.py summarize <csv> --by <cột>` | Bảng trung bình ± KTC 95% |
| `python manage.py report [--figdir report/phase2/figures]` | Mọi bảng và hình của báo cáo từ `results/raw/` |

## Cấu trúc

```
spe-btl/
  manage.py          điểm chạy chung
  common/            nạp bkitevsim, luồng ngẫu nhiên CRN, thống kê, ghi kết quả
  sim/               lớp non-blocking (nbloop.py), launch.py (asyncio.run / Runner / custom loop),
                     sổ lỗi bkitevsim (BUGS.md)
  models/
    queues/          6 mô hình một hàng đợi + công thức giải tích
    network/         mạng hàng đợi Jackson
    runtimes/        mô hình DES: event loop (asyncio, Node.js), multi kernel thread (Bun, Python bỏ GIL /
                     có GIL, Spring), multi virtual thread (Loom), hàng đợi tin nhắn
  scenarios/         client open-loop (loadgen.py), kênh blocking/non-blocking, fan-out, callback/pub-sub/stream
  experiments/       cấu hình thí nghiệm, chạy ma trận, so sánh GIL / không GIL
  results/raw/       log thô do script tạo, KHÔNG sửa tay
  analysis/          định nghĩa metric, tổng hợp KTC 95%, sinh bảng và hình
  report/phase2/     LaTeX báo cáo Phase 2
  docs/              hướng dẫn đọc code, chạy mô phỏng và đọc metric
  tests/             verification + validation (manage.py test)
```

Tài liệu nên đọc:
- `docs/huong-dan-doc-code.md`: hướng dẫn đọc code, chạy mô phỏng và đọc metric (luồng một request, các bẫy khi đọc kết quả, bài tập tự kiểm tra).
- `sim/BUGS.md`: các lỗi của bkitevsim gốc và cách xử lý.
- `models/runtimes/README.md`: sơ đồ hàng đợi, tham số và nguồn của 5 hệ thống chính và 3 mốc so sánh.
- `analysis/metrics.md`: định nghĩa metric.

## Ba điều không được làm

1. Dùng thời gian thật để điều khiển mô phỏng: `asyncio.sleep(giây thật)`, `asyncio.wait_for`, `time.time()` trong logic.
2. Để `bucket_width` mặc định cho mô phỏng dài. Luôn dùng `bk.safe_bucket_width(horizon)` (lỗi B1); `NBEventLoop` đã làm việc này.
3. Sửa tay file trong `results/raw/`. Mọi con số trong báo cáo phải truy về một file log thô ở đó.
