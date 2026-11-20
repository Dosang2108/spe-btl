# Quy trình làm việc của nhóm

## Nhánh và review

- Mỗi người làm trên nhánh riêng: `tv1/...`, `tv2/...`, `tv3/...`, `tv4/...`.
- Mọi thay đổi vào `main` đều qua pull request và có một người khác duyệt:
    - TV1 duyệt cho TV2;
    - TV2 duyệt cho TV1;
    - TV3 duyệt cho TV4;
    - TV4 duyệt cho TV3.
- Trước khi mở PR, chạy `python manage.py test` và dán kết quả vào PR. Ghi rõ phần nào do AI viết.
- Người review đọc code và chạy lại ít nhất một lệnh. Nếu PR có số liệu, đối chiếu với log thô.

## Họp

- Họp đứng 15 phút vào thứ Hai, Tư, Sáu: đã xong gì, đang kẹt gì, cần ai.
- Cuối tuần walk-through: mỗi người giải thích code của mình cho người review trong 10 phút (slide PE7).

## Quy tắc với AI và dữ liệu

- Được dùng AI để viết code. Người commit chịu trách nhiệm đã đọc và chạy thử.
- Không dán con số vào báo cáo bằng tay. Bảng và hình sinh từ `results/raw/` bằng script.
- Không xoá lần chạy xấu; ghi lý do loại vào `results/EXCLUDED.md`.
- Mỗi kết luận trong báo cáo phải chỉ ra được dòng log hoặc dòng CSV đỡ cho nó.
- Không dùng thời gian thật (`time.time`, `asyncio.sleep` với giây thật, `asyncio.wait_for`) trong logic mô phỏng.
