# spe-btl – BTL Đánh giá hiệu năng hệ thống (CO3007, HK261)

Repo chung của nhóm 4 người. Yêu cầu duy nhất lấy từ đề `hk261_BKsyspeEvsim.pdf` và thông báo của thầy. Toàn bộ mô phỏng chạy trên bộ mô phỏng **bkitevsim** của thầy và **không sửa code gốc**.

## Cài đặt

1. Cần Python ≥ 3.10. Nên dùng 3.13; muốn chạy `TaskGroup` thì cần ≥ 3.11. Không cần cài thêm thư viện nào.
2. Đặt folder này **cạnh** folder bộ mô phỏng của thầy:
   ```
   D:\Subject\dghn\
     hk261_spe_BKsyspeEvsim (1)\hk261_spe_BKsyspeEvsim\bkitevsim\...
     spe-btl\                     <- repo này
   ```
   Nếu để chỗ khác, đặt biến môi trường `BKITEVSIM_PATH` trỏ tới thư mục chứa folder `bkitevsim`.
3. Kiểm tra:
   ```
   cd D:\Subject\dghn\spe-btl
   python manage.py check
   python manage.py test
   ```

## Lệnh chính

| Lệnh | Việc |
|---|---|
| `python manage.py samples` | Chạy 3 demo gốc của thầy. **Cả nhóm chạy và đọc trace trước** |
| `python manage.py verify` | Test verification nhanh: lớp non-blocking và các lỗi bkitevsim |
| `python manage.py test` | Toàn bộ test, gồm cả validation với giải tích |
| `python manage.py queue --model mmck --lam 3 --mu 1 --c 4 --K 8` | 6 mô hình hàng đợi so với giải tích |
| `python manage.py network` | Mạng Jackson so với giải tích |
| `python manage.py channel --lam 0.4 --K 3` | Blocking vs non-blocking |
| `python manage.py fanout --n 3 --p-loss 0.05 --timeout 8` | So sánh `future` / `gather` / `as_completed` / `taskgroup` |
| `python manage.py matrix experiments/configs/<x>.json` | Chạy ma trận thí nghiệm, ghi `results/raw/` |
| `python manage.py gil <config> --pythons "py -3.13" "py -3.13t"` | So sánh GIL / không GIL |
| `python manage.py summarize <csv> --by <cột>` | Bảng trung bình ± KTC 95% |

Có `make` thì dùng được `make test`, `make verify`… (xem `Makefile`).

## Cấu trúc và phân công

```
spe-btl/
  manage.py          điểm chạy chung
  common/            nạp bkitevsim, luồng ngẫu nhiên CRN, thống kê, ghi kết quả  (cả nhóm)
  sim/               TV1: lớp non-blocking (nbloop.py), sổ lỗi bkitevsim (BUGS.md), patches/
  models/queues/     TV2: 6 mô hình hàng đợi + công thức giải tích
  models/network/    TV2: mạng hàng đợi Jackson
  scenarios/         TV3: kênh blocking/non-blocking, fan-out với các cơ chế asyncio
  experiments/       TV3 chạy, TV4 thiết kế: cấu hình thí nghiệm, so sánh GIL/no-GIL
  results/raw/       kết quả thô do script tạo, KHÔNG sửa tay
  analysis/          TV4: định nghĩa metric, tổng hợp KTC 95%
  report/            TV4 ghép: báo cáo LaTeX Phase 1/2, khung chấm chéo Phase 3
  tests/             verification + validation (TV1, TV2)
  docs/              truy vết yêu cầu đề, quy trình nhóm
```

Mỗi folder có `README.md` gồm: những gì đã có, checklist việc cần làm, và định nghĩa hoàn thành. Bắt đầu từ:
- `docs/00-yeu-cau-de.md`: bảng yêu cầu đề → code → người phụ trách → trạng thái.
- `docs/01-quy-trinh-nhom.md`: nhánh, review, quy tắc dùng AI.
- `sim/BUGS.md`: các lỗi của bkitevsim gốc mà ai cũng phải biết trước khi code.

## Ba điều không được làm

1. Dùng thời gian thật để điều khiển mô phỏng: `asyncio.sleep(giây thật)`, `asyncio.wait_for`, `time.time()` trong logic.
2. Để `bucket_width` mặc định cho mô phỏng dài. Luôn dùng `bk.safe_bucket_width(horizon)` (lỗi B1).
3. Sửa tay hoặc xoá file trong `results/raw/`.

## Trạng thái lúc khởi tạo

- `python manage.py test` đạt 19/19 test trên Python 3.13 (có GIL và free-threaded).
- Còn thiếu: phần lớn tài liệu 10 bước, `asyncio.Runner` và custom loop, mở rộng mạng hàng đợi, phân tích và báo cáo. Chi tiết trong từng `README.md`.
