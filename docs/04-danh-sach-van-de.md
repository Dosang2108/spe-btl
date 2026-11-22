# Danh sách vấn đề đã phát hiện và cách xử lý

Rà soát ngày 22/11/2026 trên commit `ecfe0cb`, đối chiếu với BTL_contex (ghi chú của thầy, PDF diễn đàn "Hỏi đáp về nội dung BTL" ngày 12/11), bkitevsim của thầy và repo so sánh bên ngoài. Kiểm tra bằng `python manage.py test` và chạy thử mô phỏng.

Trạng thái: **Đã sửa** (có commit), **Chưa sửa** (cần nhóm quyết định hoặc làm tiếp), **Ghi nhận** (không phải lỗi code, cần hiểu và nêu trong báo cáo).

**Đây là sổ theo dõi sống, cập nhật liên tục:**
- Phát hiện vấn đề mới: thêm một dòng vào bảng phù hợp, đánh số tiếp theo (không đánh lại số cũ), ghi bằng chứng cụ thể (lệnh, file:dòng, con số).
- Sửa xong một vấn đề ở mục 2: chuyển dòng đó sang mục 1, giữ nguyên số, điền cách sửa, file và commit.
- Cập nhật file này trong cùng commit với bản sửa.

## 1. Đã sửa

| # | Vấn đề | Bằng chứng / ảnh hưởng | Cách sửa | File | Commit |
|---|---|---|---|---|---|
| 1 | Repo không tự tìm thấy bkitevsim khi đặt thư mục `hk261_spe_BKsyspeEvsim/bkitevsim` (một cấp) cạnh repo | `python manage.py check` báo "Không tìm thấy bkitevsim"; `common/bk.py` chỉ tìm kiểu lồng hai cấp `hk261_spe_BKsyspeEvsim*/hk261_spe_BKsyspeEvsim`. Phải đặt `BKITEVSIM_PATH` mới chạy được | Tìm thêm kiểu một cấp `hk261_spe_BKsyspeEvsim*` (miễn có `bkitevsim/core`). Ghi chú trong README | `common/bk.py`, `README.md` | `f77dd30` |
| 2 | `sim/BUGS.md` ghi sai: "thầy không trả lời trực tiếp" câu hỏi về lỗi B1 (LadderQueue) | PDF diễn đàn: thầy trả lời "Được nhé, mình không có nhiều thời gian test nên có thể bỏ sót, em có thể sửa nếu bị lỗi nhé". README còn ghi cấm sửa code gốc | Ghi lại đúng câu trả lời; nêu rõ được phép vá trong `sim/patches/`; bỏ B1 khỏi danh sách câu cần hỏi thầy (còn B2, B4) | `sim/BUGS.md`, `sim/README.md`, `README.md`, `docs/00-yeu-cau-de.md` | `f77dd30` |
| 3 | So sánh không công bằng về pool kết nối DB | Chỉ Spring và Loom bị giới hạn Hikari 50 kết nối; asyncio, node, bun, py_* không giới hạn (`io_pool = None`). Khi tăng tải chỉ phía Java bị nghẽn DB | `runtime_compare.json`: đặt `io_pool = 50` cho asyncio, node, bun, py_nogil, py_gil; node_cluster mỗi process 12 (tổng 48, vì mỗi process có pool riêng). Cập nhật bảng tham số | `experiments/configs/runtime_compare.json`, `models/runtimes/README.md` | `f77dd30` |
| 4 | Spring và Loom không có `cpu_scale`, `io_scale` | Mọi runtime khác có hai hệ số này để hiệu chỉnh từ số đo hệ thống thật; thiếu thì không hiệu chỉnh được mô hình Java | Thêm `cpu_scale`, `io_scale` vào `SpringPlatformThreads` và `SpringLoom` (kể cả nhánh bị pin); `DbMixin.io_step` nhận thời gian I/O đã nhân hệ số; hàm kiểm tra chung `check_scales`. Thêm 5 test: Loom và Spring `cpu_scale = 0.5` khớp M/M/2 với µ = 2; Loom `io_scale = 2` cho W = 2·E[io]; hệ số 1.0 cho kết quả giống hệt khi không truyền; hệ số ≤ 0 bị từ chối | `models/runtimes/base.py`, `kernel_thread.py`, `virtual_thread.py`, `tests/test_runtimes.py` | `f77dd30` |
| 5 | Chạy tay bằng CLI ra kết quả khác thí nghiệm | `manage.py runtime` dùng mặc định `io_mean = 10`, `p_db = 1.0`, `p_fs = 0.1` và tham số runtime trong `registry.py` (bun pool 4, không `io_pool`), trong khi thí nghiệm dùng `io_mean = 50`, `p_db = 0.2`, `p_fs = 0.05`, bun pool 16 | Thêm `--config`, mặc định đọc workload và `runtime_params` từ `runtime_compare.json`; cờ dòng lệnh ghi đè; `--config none` dùng mặc định cũ. In ra file cấu hình đang dùng | `scenarios/loadgen.py`, `README.md`, `scenarios/README.md` | `f77dd30` |
| 6 | Tài liệu ghi "chưa đăng link" bài so sánh bên ngoài | Nhóm đã đăng link lên diễn đàn | Đổi trạng thái thành đã đăng | `docs/00-yeu-cau-de.md`, `docs/02-doc-bai-so-sanh.md` | `f77dd30` |
| 7 | README ghi trạng thái test cũ ("40/40", rồi "29/29, toàn bộ chưa chạy lại") | Thực tế sau các thay đổi có 54 test | Chạy toàn bộ `python manage.py test`: 54/54 đạt (Python 3.12.3, GIL, Linux, khoảng 92 giây); cập nhật README | `README.md` | `f77dd30` |
| 8 | Thiếu tài liệu giúp thành viên tự đọc code, chạy mô phỏng, đọc metric | Không có chỗ giải thích luồng một request, nghĩa từng metric, các bẫy khi đọc kết quả | Viết `docs/03-huong-dan-doc-code.md` (luồng request, lõi DES, metric, kiểm tra nhanh, bài tập có số liệu chạy thật); README trỏ tới | `docs/03-huong-dan-doc-code.md`, `README.md` | `c9b0789` |

## 2. Chưa sửa

| # | Vấn đề | Bằng chứng / ảnh hưởng | Hướng xử lý đề xuất |
|---|---|---|---|
| 9 | Một số mô hình cho kết quả **giống hệt từng chữ số** cùng seed: `py_nogil` ≡ `loom`; `py_gil` ≡ `node` (≈ `asyncio`); `spring` ≈ `loom` với I/O 50 ms | Chạy `run()` cùng seed 7, λ = 2: py_nogil và loom cùng `ok = 4885`, `latency_mean = 49.2541...`. Nếu nộp như hiện tại, kết luận chỉ là "1 CPU so với 4 CPU". Nguyên nhân: mô hình chưa có chi phí kernel thread (tạo thread, context switch, bộ nhớ); GIL là 1 server giống event loop; 200 thread Tomcat chỉ nghẽn khi I/O dài | (a) thêm tham số chi phí kernel thread (có nguồn hoặc làm factor quét); (b) đưa vào ma trận các factor làm lộ khác biệt: `io_mean` (50, 200), `threads` của Spring, `p_pin` và `jdk` của Loom; (c) giải thích trong báo cáo vì sao các cặp trùng nhau. Thử `--io-mean 200`, λ = 1.5: spring X = 0.83, loom X = 1.34 |
| 10 | Chưa có log thô hợp lệ cho `runtime_compare` | Hai lần chạy trong `results/raw/` đã bị loại (`results/EXCLUDED.md`); lần chạy 22/11 có `git_dirty: true` (chạy trên code chưa commit, không tái lập chính xác được) | Chốt ma trận (mục 9) rồi chạy `python manage.py matrix ...` trên code đã commit |
| 11 | Chưa chạy validation đầy đủ cho 6 mô hình hàng đợi và mạng Jackson | Test hiện dùng horizon ngắn; chưa có log thô với horizon ≥ 20000, 10 lần lặp, 2 mức tải | `python manage.py matrix experiments/configs/queue_validation.json`, mở rộng mức tải nếu cần |
| 12 | Chưa chạy so sánh GIL / không GIL với mô hình runtime | `experiments/gil_compare.py` có sẵn nhưng chưa chạy lại; cần Python 3.13t | Cài bản free-threaded, chạy `python manage.py gil ...`; kỳ vọng metric mô phỏng giống hệt, chỉ thời gian thật khác |
| 13 | Phần A (`bench/`, đo hệ thống thật) chưa có code | Mọi `cpu_scale`, `io_scale` đang là 1.0; mô hình chỉ so sánh cấu trúc hàng đợi | Tuỳ thời gian: đo tối thiểu ở tải thấp để hiệu chỉnh; nếu không kịp, ghi rõ là hạn chế trong báo cáo |
| 14 | Event chưa có độ ưu tiên (lỗi B11), trái mục 5.1 của đề | `Event` của bkitevsim chỉ sắp theo timestamp | Thêm khoá sắp xếp phụ ở tầng `sim/` hoặc vá trong `sim/patches/` (thầy cho phép sửa) |
| 15 | Lỗi giao tiếp mới ở mức kịch bản | Có timeout, reject, hết giờ chờ kết nối DB, `p_loss` trong `fanout.py`; chưa có ở lớp nền | Thêm `send(..., loss_prob=p)` với luồng ngẫu nhiên riêng trong `NBProcess` |
| 16 | Các cơ chế thầy nêu trên diễn đàn 12/11 chưa làm | Callback thuần, pub/sub `send()`/`recv()`, `StreamReader`/`StreamWriter` | Thêm giá trị mới cho tham số cơ chế trong `scenarios/`, chạy cùng workload và seed |
| 17 | Phân tích và báo cáo chưa có | `analysis/` mới có `summarize.py`; `report/` trống | Script vẽ hình, KTC 95%, phân tích 2^k r; ghép báo cáo |

## 3. Ghi nhận (không phải lỗi code)

| # | Điểm cần biết | Chi tiết |
|---|---|---|
| 18 | Hạn nộp | Diễn đàn 12/11: hạn phase 2 là **25/11**, chỉ cần hoàn thành source code mô phỏng; phase 3 (chấm chéo) sau đó. Các kế hoạch do AI sinh trong BTL_contex ghi lịch khác, không ràng buộc |
| 19 | 6 mô hình hàng đợi không phải trọng tâm | Thầy: "Chả liên quan gì 6 loại hàng đợi", hàng đợi là công cụ. Repo dùng chúng để kiểm chứng công cụ DES, đúng tinh thần này |
| 20 | Nguy cơ xung đột khi gộp nhánh virtual thread | Commit `f77dd30` sửa `virtual_thread.py`, `kernel_thread.py` (lớp Spring), `base.py` (`io_step`), `runtime_compare.json`. Nhánh rẽ từ commit cũ cần `git rebase origin/main`; khi có xung đột trong `SpringLoom.handle` hoặc `_handle_pinned`, giữ phép nhân `* self.cpu_scale`, `* self.io_scale` |
| 21 | `runtime_compare.json` bị sửa nhưng giữ nguyên `name` | Trái quy tắc "đổi cấu hình thì đổi tên"; chấp nhận được vì mọi lần chạy cũ đã bị loại. Từ lần chạy chính thức trở đi không sửa file này nữa |
| 22 | Đọc `u_cpu` cẩn thận | Với node, asyncio là mức bận của 1 event loop; với py_gil là của GIL; với py_nogil, spring, loom, bun là trung bình 4 core. Chi tiết ở `docs/03-huong-dan-doc-code.md` mục 8 |
