# Ghi chú đọc bài so sánh bên ngoài (nội bộ, KHÔNG phải report)

Người phụ trách: TV4. Theo kế hoạch: nhóm tìm một bài so sánh có sẵn của người khác và đăng link lên mục thầy mở trên diễn đàn. **Không làm report về bài này.** Mục đích là đọc để thấy ứng dụng thực tế của môn học và nhận ra chỗ họ làm thiếu căn cứ, không làm theo họ. **Không lấy số liệu của họ làm kết quả của nhóm.**

- Bài đã chọn: repo so sánh Java virtual thread, Node.js, Bun: https://github.com/serwreckerrr/java-virtual-thread-nodejs-bun-comparision (bản clone nằm cạnh repo này, folder `java-virtual-thread-nodejs-bun-comparision`).
- Trạng thái: chưa đăng link lên diễn đàn.

## Chỗ thiếu căn cứ đã kiểm chứng

| # | Quan sát | Bằng chứng trong repo của họ | Bài học cho nhóm |
|---|---|---|---|
| 1 | RPS dùng để xếp hạng tính cả response lỗi | `README.md` dòng 76 xếp Node.js Cluster hạng nhất với 87,047 RPS; `result_nodejs_fair.txt` ghi `Requests/sec: 87047.71` và `Non-2xx or 3xx responses: 5231877` trên tổng 5231877 request, tức 100% response là lỗi | Metric chính của nhóm là goodput (`X` = số request thành công / thời gian), tách riêng tỉ lệ timeout, từ chối, lỗi (`analysis/metrics.md`) |

## Việc đọc tiếp

Đọc theo 10 bước và các lỗi thường gặp trong slide PE2; chỉ ghi vào bảng trên điều đã kiểm chứng được bằng file của họ:
- mục tiêu và ranh giới hệ thống có rõ không;
- workload có đại diện không, mỗi cấu hình chạy mấy lần, có khoảng tin cậy không;
- có xác định tài nguyên nghẽn không;
- tham số cấu hình có giống nhau giữa các bên không (ví dụ `maximum-pool-size: 50` trong `src/main/resources/application.yml`).

## Phần nhóm có dùng từ bài này

Chỉ dùng **giá trị cấu hình** làm tham số đầu vào cho mô hình, có ghi nguồn: kích thước pool Hikari 50 (`models/runtimes/README.md`). Không dùng kết quả đo của họ.
