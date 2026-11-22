# Lần chạy bị loại (giữ file, ghi lý do)

| File | Ngày loại | Lý do |
|---|---|---|
| `raw/runtime_compare__20261121-005317__py3.13.3-gil.csv` | 22/11/2026 | Theo cách phân loại cũ (thread / function / data based), chỉ có 5 cấu hình; Bun được mô hình như Node.js. Thay bằng cấu hình 8 runtime theo ba cách tiếp cận của thầy. |
| `raw/runtime_compare__20261122-202450__py3.13.3-gil.csv` | 22/11/2026 | Tham số do nhóm tự chọn chi phối kết quả: `py_*` dùng pool 8 thread (với I/O 50 ms chỉ chịu được khoảng 0,16 request/ms nên sập ở mọi λ), `bun` dùng một pool I/O file 4 thread chung (ít hơn tổng 16 của node_cluster nên nghẽn ở λ ≥ 2). Đã đổi `py_*` thành mỗi request một thread (`ThreadingHTTPServer`) và `bun` `pool_size = 16`; cần chạy lại. |
