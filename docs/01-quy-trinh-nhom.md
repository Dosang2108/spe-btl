# Quy trình làm việc của nhóm

Theo mục "Kiểm soát chất lượng và review chéo" của kế hoạch nhóm.

## Nhánh và review

- Mỗi người làm trên nhánh riêng: `tv1/...`, `tv2/...`, `tv3/...`, `tv4/...`.
- Mọi thay đổi vào `main` đều qua pull request và có một người khác duyệt, theo cặp ở bảng vai trò:
    - TV1 duyệt cho TV2 (Spring Loom, Spring, Python bỏ GIL / có GIL);
    - TV2 duyệt cho TV3 (Python asyncio, Node.js, Bun, client);
    - TV3 duyệt cho TV4 (metric, thí nghiệm, báo cáo);
    - TV4 duyệt cho TV1 (bộ mô phỏng, kiểm chứng công cụ DES, test).
- **Trước khi mở PR:** chạy `python manage.py test` (tương đương `make verify` trong kế hoạch) và ghi trong PR: đã chạy lệnh gì, kết quả ra sao, phần nào do AI viết.
- **Người review** đọc code, chạy lại ít nhất một ca và kiểm tra con số có khớp log thô trong `results/raw/` không.

## Họp

- Họp đứng 15 phút vào thứ Hai, Tư, Sáu: đã xong gì, đang kẹt gì, cần ai.
- Cuối tuần walk-through: mỗi người giải thích phần của mình cho người review trong 10 phút (kỹ thuật structured walk-through, slide PE7).

## Quy tắc với AI và dữ liệu

- Được dùng AI để viết code. Người commit chịu trách nhiệm đã đọc và chạy thử.
- Không dán con số vào báo cáo bằng tay. Bảng và hình được sinh từ `results/raw/` bằng script trong `analysis/`.
- Không xoá lần chạy xấu; lần chạy bị loại được giữ lại và ghi lý do vào `results/EXCLUDED.md`.
- Mỗi lần chạy ghi đủ commit hash, cấu hình, seed, phiên bản Python, có bật GIL hay không, thông tin máy. `manage.py matrix` tự ghi các thông tin này vào file `.meta.json` cạnh file CSV.
- Không lấy số liệu của repo so sánh bên ngoài làm kết quả của nhóm; bài của họ chỉ để đọc tham khảo (`docs/02-doc-bai-so-sanh.md`).
- Khi AI viết kết luận, người phụ trách phải chỉ ra được dòng log hoặc dòng CSV nào đỡ cho kết luận đó.
- Trước mỗi lần nộp, TV4 chọn ngẫu nhiên 10 con số trong báo cáo và truy ngược về log thô.
- Không dùng thời gian thật (`time.time`, `asyncio.sleep` với giây thật, `asyncio.wait_for`) trong logic mô phỏng.
- Không dùng emoji hay ký hiệu icon trong file hay code; tài liệu viết bằng tiếng Việt.
