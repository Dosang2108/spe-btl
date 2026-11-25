# Lần chạy bị loại (giữ file, ghi lý do)

| File | Ngày loại | Lý do |
|---|---|---|
| `raw/runtime_compare__20261121-005317__py3.13.3-gil.csv` | 22/11/2026 | Theo cách phân loại cũ (thread / function / data based), chỉ có 5 cấu hình; Bun được mô hình như Node.js. Thay bằng cấu hình 8 runtime theo ba cách tiếp cận của thầy. |
| `raw/runtime_compare__20261122-202450__py3.13.3-gil.csv` | 22/11/2026 | Tham số do nhóm tự chọn chi phối kết quả: `py_*` dùng pool 8 thread (với I/O 50 ms chỉ chịu được khoảng 0,16 request/ms nên sập ở mọi λ), `bun` dùng một pool I/O file 4 thread chung (ít hơn tổng 16 của node_cluster nên nghẽn ở λ ≥ 2). Đã đổi `py_*` thành mỗi request một thread (`ThreadingHTTPServer`) và `bun` `pool_size = 16`; cần chạy lại. |
| `raw/loom_pinning__20261123-214548__py3.13.3-gil.csv` | 23/11/2026 | `git_dirty: true`: bắt đầu khi `manage.py` và tài liệu có thay đổi chưa commit (không đụng mô phỏng, nhưng không tái lập chính xác được). Đã chạy lại trên commit `75d7676`. |
| `raw/py_thread_cost__20261123-215156__py3.13.3-gil.csv` | 23/11/2026 | Như trên (`git_dirty: true`). Đã chạy lại trên commit `75d7676`. |
| `raw/py_thread_cost__20261123-231538__py3.13.3-gil.csv` | 23/11/2026 | `git_dirty: true`: bắt đầu khi `results/EXCLUDED.md` có thay đổi chưa commit. Chạy lại sau khi commit. |
| `raw/channel_mode_x_load__20261125-214005__py3.13.3-gil.csv` | 25/11/2026 | `git_dirty: true`: chạy trước khi commit phần sửa B11 và `scenarios/mechanisms.py`. Đã chạy lại trên commit `a516b70`; mọi metric giống hệt (trừ `run_wall_s`). |
| `raw/fanout_mechanisms__20261125-214210__py3.13.3-gil.csv` | 25/11/2026 | `git_dirty: true`: chạy trước khi commit phần sửa B11 và `scenarios/mechanisms.py`. Đã chạy lại trên commit `a516b70`; mọi metric giống hệt (trừ `run_wall_s`). |
| `raw/gil_compare__20261125-213919__interp0.csv` | 25/11/2026 | `git_dirty: true`: chạy trước khi commit phần sửa B11 và `scenarios/mechanisms.py`. Đã chạy lại trên commit `a516b70`; mọi metric giống hệt (trừ `run_wall_s`). |
| `raw/gil_compare__20261125-213919__interp1.csv` | 25/11/2026 | `git_dirty: true`: chạy trước khi commit phần sửa B11 và `scenarios/mechanisms.py`. Đã chạy lại trên commit `a516b70`; mọi metric giống hệt (trừ `run_wall_s`). |
